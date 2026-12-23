from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import applications as bot_apps
from app.bot import notifier
from app.core.config import Settings
from app.domain import applications
from tests.conftest import register
from tests.test_profile_questions import FakeCallback, FakeMessage, Sent, link_chat


class Command:
    def __init__(self, args: str | None) -> None:
        self.args = args


class CardMessage(FakeMessage):
    edited: tuple[str, Any] | None = None

    async def edit_text(self, text: str, reply_markup: Any = None) -> None:
        self.edited = (text, reply_markup)


@pytest.fixture
async def chat(client: AsyncClient, db: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    @asynccontextmanager
    async def factory() -> AsyncIterator[AsyncSession]:
        yield db

    monkeypatch.setattr(bot_apps, "get_sessionmaker", lambda: factory)
    monkeypatch.setattr(bot_apps, "Message", FakeMessage)
    Sent.messages = []
    await register(client)
    await link_chat(db)


def buttons(markup: Any) -> dict[str, str]:
    return {b.text: b.callback_data for row in markup.inline_keyboard for b in row}


@pytest.mark.parametrize(
    ("text", "low", "high", "period", "currency"),
    [
        ("3.200-3.600 €", 3200, 3600, "month", "EUR"),
        ("17,50 €/h", Decimal("17.5"), Decimal("17.5"), "hour", "EUR"),
        ("$25/hr", 25, 25, "hour", "USD"),
        ("48 000 € в год", 48000, 48000, "year", "EUR"),
        ("400 USD fixed", 400, 400, "project", "USD"),
    ],
)
def test_parse_pay(text: str, low: Any, high: Any, period: str, currency: str) -> None:
    assert bot_apps.parse_pay(text, "ru") == {
        "pay_min": low, "pay_max": high, "pay_period": period, "currency": currency,
    }  # fmt: skip


def test_unclear_pay_is_left_unknown() -> None:
    assert bot_apps.parse_pay("nach Vereinbarung", "de") == {}
    assert bot_apps.parse_pay("20 €/год", "uk")["pay_period"] == "hour"


async def test_add_change_and_undo(client: AsyncClient, chat: None) -> None:
    message = FakeMessage(555, "")
    await bot_apps.on_add(message, Command("Muster GmbH; Koch; 3.000 €"))  # type: ignore[arg-type]
    card = Sent.messages[-1]
    assert card[1].startswith("Muster GmbH · Koch")
    callback_data = buttons(card[2])["Собеседование"]
    assert len(callback_data.encode()) <= 64  # Telegram's limit

    card_message = CardMessage(555, "")
    callback = FakeCallback(card_message, callback_data)
    await bot_apps.on_change(callback)  # type: ignore[arg-type]
    assert callback.answered == "Статус: Собеседование"
    [app] = (await client.get("/applications")).json()
    assert (app["status"], app["pay_min"]) == ("interview", 3000)

    assert card_message.edited is not None
    undo = FakeCallback(card_message, buttons(card_message.edited[1])["↩ Отменить"])
    await bot_apps.on_change(undo)  # type: ignore[arg-type]
    assert (await client.get("/applications")).json()[0]["status"] == "applied"

    await bot_apps.on_add(message, Command("MUSTER; Sous-Chef"))  # type: ignore[arg-type]
    assert "уже откликался" in Sent.messages[-2][1]


async def test_usage_bid_and_foreign_buttons(client: AsyncClient, chat: None) -> None:
    message = FakeMessage(555, "")
    await bot_apps.on_add(message, Command("nur Firma"))  # type: ignore[arg-type]
    assert "/add" in Sent.messages[-1][1]
    await bot_apps.on_bid(message, Command("Client; Landing page; $25/hr"))  # type: ignore[arg-type]
    [app] = (await client.get("/applications?kind=freelance")).json()
    assert app["currency"] == "USD"

    client.cookies.clear()
    await register(client, "other@example.com")
    own = (await client.post("/applications", json={"company": "X", "title": "Y"})).json()
    callback = FakeCallback(CardMessage(555, ""), f"as:{own['id']}:offer")
    await bot_apps.on_change(callback)  # type: ignore[arg-type]
    assert callback.answered == "Этого отклика больше нет."


async def test_reminder_once_a_day(
    client: AsyncClient, db: AsyncSession, chat: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[str] = []

    class FakeBot:
        def __init__(self, token: str) -> None:
            self.session = self

        async def send_message(self, chat_id: int, text: str) -> None:
            sent.append(text)

        async def close(self) -> None:
            pass

    @asynccontextmanager
    async def factory() -> AsyncIterator[AsyncSession]:
        yield db

    monkeypatch.setattr(notifier, "Bot", FakeBot)
    settings = Settings(telegram_bot_token=SecretStr("1:x"))
    today = applications.today()
    noon = datetime(today.year, today.month, today.day, 11, tzinfo=UTC)

    async def remind(now: datetime) -> int:
        return await notifier.send_daily_reminders(factory, settings, now)

    assert await remind(noon) == 0  # nothing to do, nothing sent
    old = (today - timedelta(days=9)).isoformat()
    await client.post("/applications", json={"company": "Muster", "title": "K", "applied_on": old})
    assert await remind(noon.replace(hour=2)) == 0  # not at night
    assert await remind(noon) == 1
    assert "Muster: напомнить о себе, тишина 9 дн." in sent[0]
    assert await remind(noon + timedelta(hours=1)) == 0
    assert await remind(noon + timedelta(days=1)) == 1
