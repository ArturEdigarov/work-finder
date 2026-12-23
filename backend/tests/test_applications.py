import io
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from openpyxl import load_workbook
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Application, ApplicationEvent
from app.domain import application_stats, applications
from tests.conftest import PASSWORD, register

TODAY = applications.today()


def ago(days: int) -> str:
    return (TODAY - timedelta(days=days)).isoformat()


async def add(client: AsyncClient, **fields: Any) -> dict[str, Any]:
    body = {"company": "Nordlicht GmbH", "title": "Koch"} | fields
    resp = await client.post("/applications", json=body)
    assert resp.status_code == 201, resp.text
    data: dict[str, Any] = resp.json()
    return data


async def move(client: AsyncClient, app: dict[str, Any], status: str, **body: Any) -> Any:
    resp = await client.post(f"/applications/{app['id']}/status", json={"status": status} | body)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def funnel(client: AsyncClient, kind: str = "job") -> dict[str, int]:
    data = (await client.get(f"/applications/stats?kind={kind}")).json()
    return {s["status"]: s["count"] for s in data["funnel"]}


# --- create, edit, delete -----------------------------------------------------------------


async def test_only_company_and_title_are_required(client: AsyncClient) -> None:
    await register(client)
    app = await add(client)
    assert (app["status"], app["applied_on"]) == ("applied", TODAY.isoformat())
    assert app["pay_min"] is None and app["fit_pct"] is None

    empty = await client.post("/applications", json={"company": "  ", "title": "Koch"})
    assert empty.status_code == 422


async def test_edit_changes_only_sent_fields(client: AsyncClient) -> None:
    await register(client)
    app = await add(client, notes="n", pay_min=3000, pay_max=3400)
    resp = await client.patch(f"/applications/{app['id']}", json={"location": "Hameln"})
    data = resp.json()
    assert (data["location"], data["notes"], data["pay_max"]) == ("Hameln", "n", 3400)

    cleared = await client.patch(f"/applications/{app['id']}", json={"notes": None})
    assert cleared.json()["notes"] is None
    kept = await client.patch(f"/applications/{app['id']}", json={"company": None})
    assert kept.json()["company"] == "Nordlicht GmbH"


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"url": "javascript:alert(1)"}, "invalid_url"),
        ({"pay_min": 4000, "pay_max": 3000}, "pay_range_invalid"),
        ({"applied_on": (TODAY + timedelta(days=1)).isoformat()}, "date_in_future"),
        ({"status": "viewed"}, "status_not_allowed"),
        ({"status": "replied", "applied_on": ago(1), "status_on": ago(3)}, "status_before_applied"),
    ],
)
async def test_rejected_input(client: AsyncClient, fields: dict[str, Any], code: str) -> None:
    await register(client)
    body = {"company": "A", "title": "B"} | fields
    resp = await client.post("/applications", json=body)
    assert (resp.status_code, resp.json()["detail"]) == (422, code)


async def test_other_users_see_nothing(client: AsyncClient) -> None:
    await register(client)
    app = await add(client)
    client.cookies.clear()
    assert (await client.get("/applications")).status_code == 401
    await register(client, "other@example.com")
    assert (await client.get("/applications")).json() == []
    path = f"/applications/{app['id']}"
    assert (await client.get(path)).status_code == 404
    assert (await client.patch(path, json={"notes": "x"})).status_code == 404
    assert (await client.delete(path)).status_code == 404
    assert (await client.post(f"{path}/status", json={"status": "offer"})).status_code == 404


async def test_employer_is_encrypted_exported_and_deleted(
    client: AsyncClient, db: AsyncSession
) -> None:
    await register(client)
    await add(client, notes="Frau Weber anrufen", contact="weber@example.com")
    row = (await db.execute(text("SELECT * FROM applications"))).mappings().one()
    stored = " ".join(str(v) for v in row.values())
    assert "Nordlicht" not in stored and "Weber" not in stored and "weber@" not in stored

    exported = (await client.get("/me/export")).json()["applications"]
    assert exported[0]["company"] == "Nordlicht GmbH"
    assert exported[0]["history"] == [{"status": "applied", "date": TODAY.isoformat()}]

    assert (await client.post("/me/delete", json={"password": PASSWORD})).status_code == 204
    assert await db.scalar(select(func.count()).select_from(Application)) == 0
    assert await db.scalar(select(func.count()).select_from(ApplicationEvent)) == 0


# --- status, history, undo ----------------------------------------------------------------


async def test_rejection_after_interview_keeps_the_interview(client: AsyncClient) -> None:
    await register(client)
    app = await add(client, applied_on=ago(10))
    await move(client, app, "interview", on=ago(4))
    data = await move(client, app, "rejected")
    assert [e["status"] for e in data["events"]] == ["applied", "interview", "rejected"]
    assert await funnel(client) == {
        "applied": 1, "replied": 1, "interview": 1, "offer": 0, "accepted": 0,
    }  # fmt: skip


async def test_moving_back_corrects_and_undo_restores(client: AsyncClient) -> None:
    await register(client)
    app = await add(client, applied_on=ago(10))
    await move(client, app, "interview", on=ago(4))
    await move(client, app, "offer")
    data = await move(client, app, "replied")
    assert (await funnel(client))["interview"] == 0
    assert data["can_undo"]

    data = (await client.post(f"/applications/{app['id']}/undo")).json()
    assert data["status"] == "offer"
    assert [(e["status"], e["happened_on"]) for e in data["events"]] == [
        ("applied", ago(10)), ("interview", ago(4)), ("offer", ago(0)),
    ]  # fmt: skip
    again = await client.post(f"/applications/{app['id']}/undo")
    assert (again.status_code, again.json()["detail"]) == (422, "nothing_to_undo")


async def test_saved_is_not_counted_until_sent(client: AsyncClient) -> None:
    await register(client)
    app = await add(client, status="saved", pay_min=9000)
    stats = (await client.get("/applications/stats")).json()
    assert (stats["applied"], stats["saved"], stats["pay"]) == (0, 1, [])

    data = await move(client, app, "applied")
    assert data["applied_on"] == TODAY.isoformat()
    data = await move(client, app, "saved")
    assert data["applied_on"] is None and [e["status"] for e in data["events"]] == ["saved"]
    data = (await client.post(f"/applications/{app['id']}/undo")).json()
    assert (data["status"], data["applied_on"]) == ("applied", TODAY.isoformat())


async def test_entered_afterwards(client: AsyncClient) -> None:
    await register(client)
    app = await add(client, applied_on=ago(20), status="rejected", status_on=ago(14))
    assert [(e["status"], e["happened_on"]) for e in app["events"]] == [
        ("applied", ago(20)), ("rejected", ago(14)),
    ]  # fmt: skip
    stats = (await client.get("/applications/stats")).json()
    assert stats["response_days"] == 6

    path = f"/applications/{app['id']}"
    moved = await client.patch(path, json={"applied_on": ago(16)})
    assert moved.json()["events"][0]["happened_on"] == ago(16)
    late = await client.patch(path, json={"applied_on": ago(2)})
    assert late.json()["detail"] == "status_before_applied"


# --- statistics ---------------------------------------------------------------------------


async def test_pay_groups_never_mix(client: AsyncClient) -> None:
    await register(client)
    await add(client, pay_min=3000, pay_max=3400)
    await add(client, pay_min=48000, pay_period="year")
    await add(client, pay_min=17, pay_period="hour")
    await add(client, pay_min=5000, currency="USD")
    await add(client)
    stats = (await client.get("/applications/stats")).json()
    assert stats["pay_known"] == 4 and stats["applied"] == 5
    groups = {(g["currency"], g["basis"]): (g["average"], g["count"]) for g in stats["pay"]}
    assert groups == {
        ("EUR", "month"): (3600, 2), ("EUR", "hour"): (17, 1), ("USD", "month"): (5000, 1),
    }  # fmt: skip


async def test_groups_fit_and_goal(client: AsyncClient) -> None:
    await register(client)
    a = await add(client, source="LinkedIn", fit_pct=80)
    await add(client, source="LinkedIn", fit_pct=60)
    await add(client)
    await add(client, kind="freelance")
    await move(client, a, "interview")
    assert (await client.put("/applications/goal", json={"weekly_goal": 12})).status_code == 204
    stats = (await client.get("/applications/stats")).json()
    assert (stats["fit_average"], stats["fit_known"], stats["response_rate"]) == (70, 2, 33)
    assert stats["by_source"] == [
        {"name": "LinkedIn", "applied": 2, "replied": 1, "interviews": 1},
        {"name": None, "applied": 1, "replied": 0, "interviews": 0},
    ]
    assert (stats["weekly_goal"], stats["sent_this_week"]) == (12, 4)  # both kinds
    assert stats["weeks"][-1]["count"] == 3 and not stats["enough_data"]


async def test_freelance_funnel_and_connects(client: AsyncClient) -> None:
    await register(client)
    won = await add(client, kind="freelance", connects=12, pay_period="project", pay_min=400)
    await add(client, kind="freelance", connects=8)
    await move(client, won, "accepted")
    await client.patch(f"/applications/{won['id']}", json={"earned": 400, "currency": "USD"})
    stats = (await client.get("/applications/stats?kind=freelance")).json()
    assert [s["status"] for s in stats["funnel"]] == [
        "applied", "viewed", "replied", "interview", "accepted",
    ]  # fmt: skip
    assert (stats["connects_spent"], stats["connects_per_reply"], stats["win_rate"]) == (20, 20, 50)
    assert stats["earned"] == [{"currency": "USD", "amount": 400}]
    offer = await client.post(f"/applications/{won['id']}/status", json={"status": "offer"})
    assert offer.json()["detail"] == "status_not_allowed"


# --- what to do next ----------------------------------------------------------------------


def make(kind: str = "job", status: str = "applied", silent: int = 0, **kw: Any) -> Application:
    on = TODAY - timedelta(days=silent)
    events = [ApplicationEvent(status=status, happened_on=on)]
    return Application(kind=kind, status=status, applied_on=on, events=events, **kw)


@pytest.mark.parametrize(
    ("app", "expected"),
    [
        (make(silent=6), None),
        (make(silent=7), "follow_up"),
        (make(silent=8, followed_up_on=TODAY), None),
        (make(silent=30, followed_up_on=TODAY), "stale"),
        (make("freelance", silent=8), None),  # no way to write first on a marketplace
        (make("freelance", silent=14), "stale"),
        (make(status="replied"), "answer"),
        (make(status="offer"), "decide"),
        (make(status="interview", next_step_on=TODAY + timedelta(days=9)), None),
        (make(status="interview", next_step_on=TODAY + timedelta(days=2)), "prepare"),
        (make(status="replied", next_step_on=TODAY + timedelta(days=2)), None),
        (make(silent=1, next_step="Call", next_step_on=TODAY - timedelta(days=1)), "step"),
        (make(status="rejected", silent=40), None),
        (make(status="accepted"), None),
    ],
)
def test_todo_rules(app: Application, expected: str | None) -> None:
    todo = applications.todo_for(app, TODAY)
    assert (todo.kind if todo else None) == expected


async def test_followed_up_clears_the_reminder(client: AsyncClient) -> None:
    await register(client)
    app = await add(client, applied_on=ago(9))
    assert app["todo"] == {"kind": "follow_up", "days": 9}
    data = (await client.post(f"/applications/{app['id']}/followed-up")).json()
    assert data["todo"] is None


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        ("Muster GmbH & Co. KG", "muster", True),
        ("Harzer IT-Haus", "Harzer IT Haus GmbH", True),
        ("SAP SE", "SAP", True),
        ("Muster Nord", "Muster Süd", False),
        ("AG", "SE", False),
    ],
)
def test_company_names(a: str, b: str, same: bool) -> None:
    assert (applications.normalize_company(a) == applications.normalize_company(b)) is same


async def test_same_company(client: AsyncClient) -> None:
    await register(client)
    await add(client)
    found = await client.post("/applications/same-company", json={"company": "NORDLICHT"})
    assert [a["title"] for a in found.json()] == ["Koch"]
    assert (await client.post("/applications/same-company", json={"company": ""})).json() == []


# --- Excel --------------------------------------------------------------------------------


async def test_excel_export(client: AsyncClient) -> None:
    await register(client)  # locale ru
    await add(client, title='=HYPERLINK("http://evil")', pay_min=3000, fit_pct=70, notes="a\x07b")
    await add(client, kind="freelance", company="Client", connects=6)
    resp = await client.get("/applications/export.xlsx")
    assert resp.status_code == 200 and ".xlsx" in resp.headers["content-disposition"]

    book = load_workbook(io.BytesIO(resp.content))
    assert book.sheetnames == ["Работа", "Фриланс", "Статистика"]
    jobs = book["Работа"]
    head = [c.value for c in jobs[1]]
    row = dict(zip(head, jobs[2], strict=True))
    assert row["Компания"].value == "Nordlicht GmbH"
    assert row["Должность"].data_type == "s"  # user text never becomes a formula
    assert row["Зарплата от"].value == 3000 and row["Совпадение"].value == 0.7
    assert row["Дата отклика"].value.date() == TODAY and row["Заметки"].value == "ab"
    assert book["Фриланс"]["D2"].value == "Заявка"


async def test_excel_export_without_data(client: AsyncClient) -> None:
    await register(client)
    resp = await client.get("/applications/export.xlsx")
    assert load_workbook(io.BytesIO(resp.content))["Работа"].max_row == 1


def test_yearly_pay_is_monthly() -> None:
    app = make(pay_min=Decimal(36000), pay_max=Decimal(48000), pay_period="year", currency="EUR")
    assert application_stats.pay_value(app) == ("month", Decimal(3500))


def test_week_starts_on_monday() -> None:
    assert application_stats.week_start(date(2026, 12, 27)) == date(2026, 12, 21)
