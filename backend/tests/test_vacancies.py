from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from procrastinate.testing import InMemoryConnector
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import vacancies as bot_vacancies
from app.db.models import Match, User, VacancySearch
from app.domain import scoring, vacancies
from app.sources.base import RawVacancy, SearchResult, SourceError, SourceQuery
from tests.conftest import register
from tests.test_bot_applications import buttons
from tests.test_profile import Env
from tests.test_profile_questions import (
    FakeCallback,
    FakeMessage,
    Sent,
    link_chat,
    ready_profile,
)

TEXT = "Wir suchen einen Koch für die Küche. Du kennst HACCP und Warenwirtschaft. " * 4
CRITERIA = {"roles": ["Koch"], "location": "Hamburg", "radius_km": 30}
HAMBURG, MUNICH = (53.55, 9.99), (48.14, 11.58)


def raw(id_: str, title: str = "Koch (m/w/d)", **fields: Any) -> RawVacancy:
    base = {"company": f"Firma {id_}", "location": "Hamburg", "points": [HAMBURG]}
    return RawVacancy(external_id=id_, url=f"https://x.de/{id_}", title=title, **(base | fields))


class FakeSource:
    kind = "arbeitsagentur"

    def __init__(self, *found: RawVacancy) -> None:
        self.found = list(found)
        self.texts: dict[str, str | None] = {}
        self.read: list[str] = []
        self.queries: list[SourceQuery] = []
        self.error: SourceError | None = None

    async def search(self, query: SourceQuery) -> SearchResult:
        self.queries.append(query)
        if self.error:
            raise self.error
        return SearchResult(self.found, HAMBURG if query.where else None)

    async def description(self, external_id: str) -> str | None:
        self.read.append(external_id)
        return self.texts.get(external_id, TEXT)


async def owner(db: AsyncSession) -> User:
    user = await db.scalar(select(User))
    assert user is not None
    return user


async def run(db: AsyncSession, source: FakeSource) -> bool:
    return await vacancies.run_search(Env(db).factory, source, (await owner(db)).id)


async def save(client: AsyncClient, **criteria: Any) -> Any:
    return await client.put("/vacancies/search", json={"criteria": CRITERIA | criteria})


async def lists(client: AsyncClient) -> dict[str, list[dict[str, Any]]]:
    data: dict[str, list[dict[str, Any]]] = (await client.get("/vacancies")).json()
    return data


async def test_suggestion_from_profile(client: AsyncClient, db: AsyncSession) -> None:
    profile = await ready_profile(client, db)
    data = (await client.get("/vacancies/search")).json()
    assert data["saved"] is False
    assert (data["criteria"]["roles"], data["criteria"]["location"]) == (["Koch"], "Hamburg")

    # An answer that is not a job title cannot be searched for: fall back to the CV.
    q = next(q for q in profile["questions"] if q["field"] == "desired_role")
    path = f"/profile/questions/{q['id']}/answer"
    await client.post(path, json={"text": "Подходит всё, хочу найти перспективную работу"})
    data = (await client.get("/vacancies/search")).json()
    assert data["criteria"]["roles"] == ["Koch"]


async def test_search_flow(client: AsyncClient, db: AsyncSession, queue: InMemoryConnector) -> None:
    await ready_profile(client, db)
    assert (await client.post("/vacancies/search")).json()["detail"] == "search_not_set_up"
    assert (await save(client)).json()["status"] == "queued"
    assert "search_vacancies" in [j["task_name"] for j in queue.jobs.values()]

    source = FakeSource(
        raw("1"),
        raw("2", points=[MUNICH], location="München"),
        raw("3", title="Küchenhilfe"),
        raw("4", company="FIRMA 1"),  # the same job through another board
    )
    source.texts["3"] = "Hilfe beim Spülen gesucht"
    assert await run(db, source)
    found = await lists(client)
    [best] = found["new"]
    assert best["title"] == "Koch (m/w/d)" and best["skills"] == ["HACCP", "Warenwirtschaft"]
    reasons = {v["location"] + v["title"]: v["reason"] for v in found["filtered"]}
    assert set(reasons.values()) == {"too_far", "off_topic", "duplicate"}
    assert "2" not in source.read  # no request for a vacancy that is out anyway

    state = (await client.get("/vacancies/search")).json()
    assert (state["status"], state["error"]) == ("idle", None) and state["succeeded_at"]

    # The next run reads nothing twice, and a skipped one stays skipped.
    await client.post(f"/vacancies/{best['id']}/skip")
    source.read.clear()
    assert await run(db, source)
    assert source.read == []
    after = await lists(client)
    assert [v["id"] for v in after["skipped"]] == [best["id"]] and after["new"] == []
    restored = (await client.post(f"/vacancies/{best['id']}/restore")).json()
    assert restored["status"] == "new"


async def test_remote_searches_the_whole_country(client: AsyncClient, db: AsyncSession) -> None:
    await ready_profile(client, db)
    await save(client, remote=True)
    source = FakeSource(
        raw("1", points=[MUNICH], home_office=True), raw("2", points=[MUNICH], home_office=False)
    )
    assert await run(db, source)
    assert [q.where for q in source.queries] == ["Hamburg", None]
    assert [v["company"] for v in (await lists(client))["new"]] == ["Firma 1"]


async def test_closed_vacancies_disappear(client: AsyncClient, db: AsyncSession) -> None:
    await ready_profile(client, db)
    await save(client)
    source = FakeSource(raw("1"), raw("2", company="B"))
    source.texts["2"] = None  # offline when we wanted to read it
    assert await run(db, source)
    assert [v["company"] for v in (await lists(client))["new"]] == ["Firma 1"]


async def test_failure_is_shown_and_retried(client: AsyncClient, db: AsyncSession) -> None:
    await register(client, "owner@example.com")
    assert (await save(client, roles=[])).json()["detail"] == "roles_required"
    assert (await save(client, location=" ")).json()["detail"] == "location_required"
    await save(client)
    source = FakeSource()
    source.error = SourceError("location_unknown")
    assert not await run(db, source)
    state = (await client.get("/vacancies/search")).json()
    assert (state["status"], state["error"]) == ("failed", "location_unknown")

    search = await db.scalar(select(VacancySearch))
    assert search is not None
    now = datetime.now(UTC)
    assert not vacancies.is_due(search, now)
    assert vacancies.is_due(search, now + timedelta(hours=2))
    search.succeeded_at = now
    assert not vacancies.is_due(search, now + timedelta(hours=2))
    search.enabled = False
    assert not vacancies.is_due(search, now + timedelta(days=2))

    # No worker is running: say so instead of "searching…" forever.
    await client.post("/vacancies/search")
    search.attempted_at = now - timedelta(hours=1)
    await db.flush()
    assert (await client.get("/vacancies/search")).json()["error"] == "worker_silent"


async def test_auto_scoring_stays_within_the_daily_share(
    client: AsyncClient, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LLM_DAILY_CAP_SCORE", "10")
    profile = await ready_profile(client, db)
    await save(client)
    await run(db, FakeSource(*(raw(str(i)) for i in range(12))))
    env, user = Env(db), await owner(db)

    chosen = await vacancies.pick_for_scoring(db, env.gate, user.id)
    assert len(chosen) == 7  # 3 of 10 stay for requests made by hand
    assert await vacancies.pick_for_scoring(db, env.gate, user.id) == []

    skill = next(f for f in profile["facts"] if f["type"] == "skill")
    env.provider.queue(
        {
            "chance_pct": 88,
            "explanation": "Passt.",
            "matches": [{"requirement": "HACCP", "fact_id": skill["id"]}],
        }
    )
    assert await scoring.run_match_score(env.factory, env.gate, chosen[3])
    best = (await lists(client))["new"][0]
    assert (best["id"], best["fit_pct"], best["fit_status"]) == (str(chosen[3]), 88, "ready")
    detail = (await client.get(f"/vacancies/{best['id']}")).json()
    assert detail["fit_details"]["matches"] == ["HACCP"] and "HACCP" in detail["text"]

    # A vacancy skipped while waiting in the queue costs nothing.
    await client.post(f"/vacancies/{chosen[0]}/skip")
    assert not await scoring.run_match_score(env.factory, env.gate, chosen[0])
    assert len(env.provider.calls) == 1

    user.role = "user"  # the subscription serves the owner only
    await db.flush()
    assert await vacancies.pick_for_scoring(db, env.gate, user.id) == []


async def test_auto_scoring_needs_the_users_skills(client: AsyncClient, db: AsyncSession) -> None:
    await ready_profile(client, db)  # knows HACCP and Warenwirtschaft
    for name in ("Grillen", "Backen", "Patisserie"):
        await client.post("/profile/facts", json={"type": "skill", "value": {"name": name}})
    await save(client)
    source = FakeSource(raw("1"), raw("2"))
    source.texts["2"] = "Wir suchen einen Koch für unser Team, gern mit HACCP. " * 4
    await run(db, source)
    [chosen] = await vacancies.pick_for_scoring(db, Env(db).gate, (await owner(db)).id)
    match = await db.get(Match, chosen)
    assert match is not None and match.vacancy.external_id == "1"


async def test_take_creates_an_application(client: AsyncClient, db: AsyncSession) -> None:
    await ready_profile(client, db)
    await client.post("/applications", json={"company": "Firma 1 GmbH", "title": "Beikoch"})
    await save(client)
    await run(db, FakeSource(raw("1", pay_max=3200, pay_period="month"), raw("2")))
    by_company = {v["company"]: v for v in (await lists(client))["new"]}
    assert (by_company["Firma 1"]["applied_before"], by_company["Firma 2"]["applied_before"]) == (
        1,
        0,
    )
    path = f"/vacancies/{by_company['Firma 1']['id']}"
    resp = await client.post(f"{path}/take", json={"status": "applied"})
    assert resp.status_code == 201
    app = (await client.get(f"/applications/{resp.json()['application_id']}")).json()
    assert (app["company"], app["status"], app["source"]) == (
        "Firma 1",
        "applied",
        "Arbeitsagentur",
    )
    assert (app["pay_max"], app["vacancy_text"]) == (3200, TEXT.strip())
    again = await client.post(f"{path}/take", json={"status": "saved"})
    assert (again.status_code, again.json()["detail"]) == (422, "vacancy_already_taken")

    export = (await client.get("/me/export")).json()
    assert len(export["vacancy_search"]["vacancies"]) == 2

    client.cookies.clear()
    await register(client, "other@example.com")
    assert (await client.get(path)).status_code == 404
    assert await lists(client) == {"new": [], "skipped": [], "filtered": []}


async def test_bot_cards(
    client: AsyncClient, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    @asynccontextmanager
    async def factory() -> AsyncIterator[AsyncSession]:
        yield db

    monkeypatch.setattr(bot_vacancies, "get_sessionmaker", lambda: factory)
    monkeypatch.setattr(bot_vacancies, "Message", FakeMessage)
    Sent.messages = []
    await ready_profile(client, db)
    await link_chat(db)
    message = FakeMessage(555, "")
    await bot_vacancies.on_jobs(message)  # type: ignore[arg-type]
    assert "настрой поиск" in Sent.messages[-1][1]

    await save(client)
    await run(db, FakeSource(raw("1")))
    await bot_vacancies.on_jobs(message)  # type: ignore[arg-type]
    _, text, markup = Sent.messages[-1]
    assert "Koch" in text and "HACCP" in text
    data = buttons(markup)["✅ Откликнулся"]
    assert len(data.encode()) <= 64
    callback = FakeCallback(message, data)
    await bot_vacancies.on_action(callback)  # type: ignore[arg-type]
    assert callback.answered == "Записал в отклики ✅"
    assert [a["title"] for a in (await client.get("/applications")).json()] == ["Koch (m/w/d)"]
    assert (await db.scalar(select(Match.status))) == "taken"
    await bot_vacancies.on_action(callback)  # type: ignore[arg-type]
    assert callback.answered == "Этой вакансии уже нет в списке."
