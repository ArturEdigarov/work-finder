from typing import Any

from httpx import AsyncClient
from procrastinate.testing import InMemoryConnector
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Application, User
from app.domain import scoring
from app.llm.provider import LLMInvalidOutput
from tests.test_profile import Env
from tests.test_profile_questions import ready_profile

VACANCY = "Wir suchen einen Koch (m/w/d) mit HACCP-Kenntnissen und Führerschein Klasse B. " * 3


def answer(fact_id: str) -> dict[str, Any]:
    return {
        "chance_pct": 74,
        "explanation": "Passt gut.",
        "matches": [
            {"requirement": "HACCP", "fact_id": fact_id},
            {"requirement": "Sushi", "fact_id": "f_invented"},
        ],
        "gaps": ["Führerschein B"],
        "missing_info": [],
    }


async def saved(client: AsyncClient, **fields: Any) -> str:
    body = {"company": "A", "title": "Koch", "status": "saved", "vacancy_text": VACANCY} | fields
    data = (await client.post("/applications", json=body)).json()
    return str(data["id"])


async def run(env: Env, db: AsyncSession) -> bool:
    app = await db.scalar(select(Application))
    assert app is not None
    return await scoring.run_fit_score(env.factory, env.gate, app.id)


async def test_score_keeps_only_matches_backed_by_facts(
    client: AsyncClient, db: AsyncSession, queue: InMemoryConnector
) -> None:
    profile = await ready_profile(client, db)
    skill = next(f for f in profile["facts"] if f["type"] == "skill")
    app_id = await saved(client)
    resp = await client.post(f"/applications/{app_id}/score")
    assert (resp.status_code, resp.json()["fit_status"]) == (202, "queued")
    assert "score_application" in [j["task_name"] for j in queue.jobs.values()]

    env = Env(db)
    env.provider.queue(answer(skill["id"]))
    assert await run(env, db)
    data = (await client.get(f"/applications/{app_id}")).json()
    assert (data["fit_pct"], data["fit_source"], data["fit_status"]) == (74, "llm", "ready")
    assert data["fit_details"]["matches"] == ["HACCP"]
    assert data["fit_details"]["gaps"] == ["Führerschein B"]

    # The applicant's name is not needed for scoring and is not sent.
    name = next(f for f in profile["facts"] if f["type"] == "personal")["value"]["full_name"]
    assert name not in env.provider.calls[0].prompt

    # Saving the form with the same number keeps the explanation; a new number replaces it.
    path = f"/applications/{app_id}"
    same = (await client.patch(path, json={"fit_pct": 74, "notes": "x"})).json()
    assert same["fit_source"] == "llm" and same["fit_details"] is not None
    own = (await client.patch(path, json={"fit_pct": 50})).json()
    assert own["fit_source"] == "manual" and own["fit_details"] is None


async def test_no_call_without_text_or_profile(client: AsyncClient, db: AsyncSession) -> None:
    await ready_profile(client, db)
    app_id = await saved(client, vacancy_text="Koch gesucht")
    resp = await client.post(f"/applications/{app_id}/score")
    assert (resp.status_code, resp.json()["detail"]) == (422, "vacancy_text_too_short")


async def test_non_owner_is_unavailable(client: AsyncClient, db: AsyncSession) -> None:
    await ready_profile(client, db)
    app_id = await saved(client)
    await client.post(f"/applications/{app_id}/score")
    user = await db.scalar(select(User))
    assert user is not None
    user.role = "user"
    await db.flush()
    env = Env(db)
    assert not await run(env, db)
    assert env.provider.calls == []
    assert (await client.get(f"/applications/{app_id}")).json()["fit_status"] == "unavailable"


async def test_invalid_output_and_manual_number_meanwhile(
    client: AsyncClient, db: AsyncSession
) -> None:
    await ready_profile(client, db)
    app_id = await saved(client)
    path = f"/applications/{app_id}"
    await client.post(f"{path}/score")
    env = Env(db)
    env.provider.queue(LLMInvalidOutput("bad"))
    assert not await run(env, db)
    assert (await client.get(path)).json()["fit_status"] == "failed"

    await client.post(f"{path}/score")
    await client.patch(path, json={"fit_pct": 55})
    assert not await run(env, db)  # the user's own number wins, no call is spent
    assert (await client.get(path)).json()["fit_pct"] == 55
