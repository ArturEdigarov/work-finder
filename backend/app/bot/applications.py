"""Applications in Telegram: add one, change its status, see what is due today.

A thin adapter over `app.domain.applications` — the same rules as on the website.
"""

import re
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.texts import t
from app.db.models import Application, ApplicationKind
from app.db.models import ApplicationStatus as S
from app.db.session import get_sessionmaker
from app.domain import accounts, applications
from app.domain.accounts import AccountError
from app.domain.application_labels import label, status_label
from app.domain.applications import PIPELINE, Todo

router = Router()

STATUS_PREFIX = "as:"  # as:<application id>:<status>
UNDO_PREFIX = "au:"
MAX_CARDS = 5
MAX_TODOS = 10
MAX_PAY = Decimal(9_999_999)
_NUMBER = re.compile(r"\d[\d.,\u00a0 ]*")


def parse_amount(raw: str) -> Decimal | None:
    """German and English notation: "3.200", "3,200", "17,50", "3 200"."""
    text = re.sub(r"[\s\u00a0]", "", raw).strip(".,")
    text = re.sub(r"[.,](?=\d{3}(\D|$))", "", text)
    try:
        return Decimal(text.replace(",", "."))
    except InvalidOperation:
        return None


def parse_pay(text: str, locale: str) -> dict[str, Any]:
    """ "3.200-3.600 €", "17 €/h", "$25/hr" → pay fields. Unclear text gives nothing."""
    amounts = [a for m in _NUMBER.findall(text) if (a := parse_amount(m)) is not None]
    if not amounts or len(amounts) > 2 or max(amounts) > MAX_PAY:
        return {}
    low = text.casefold()
    period = "month"
    if re.search(r"/\s*(h|ч|std)|hour|час|stunde|годин", low):
        period = "hour"
    if re.search(r"year|jahr|рік|p\.\s?a", low):
        period = "year"
    if re.search(r"\bгод\b", low):  # "hour" abbreviated in Ukrainian, "year" in Russian
        period = "hour" if locale == "uk" else "year"
    if re.search(r"project|projekt|проект|проєкт|fix", low):
        period = "project"
    currency = "USD" if "$" in text or "usd" in low else "EUR"
    return {
        "pay_min": min(amounts),
        "pay_max": max(amounts),
        "pay_period": period,
        "currency": currency,
    }


def _money(value: Decimal) -> str:
    return f"{value:,.2f}".removesuffix(".00").replace(",", " ")


def format_pay(
    low: Decimal | None, high: Decimal | None, currency: str, period: str, locale: str
) -> str | None:
    bounds = sorted({p for p in (low, high) if p is not None})
    if not bounds:
        return None
    amount = " - ".join(_money(b) for b in bounds)
    return f"{amount} {currency} {label(f'pay_period.{period}', locale)}"


def card_text(app: Application, locale: str) -> str:
    lines = [f"{app.company} · {app.title}", status_label(app.kind, app.status, locale)]
    if pay := format_pay(app.pay_min, app.pay_max, app.currency, app.pay_period, locale):
        lines.append(pay)
    if app.fit_pct is not None:
        lines.append(f"{label('column.fit_pct', locale)}: {app.fit_pct}%")
    return "\n".join(lines)


def card_keyboard(app: Application, locale: str) -> InlineKeyboardMarkup:
    """Stages that can come next, plus the two endings."""
    pipeline = PIPELINE[app.kind]
    position = pipeline.index(S(app.status)) if app.status in pipeline else -1
    ahead = pipeline[position + 1 :] if app.status not in applications.CLOSED else ()
    endings = () if app.status in applications.CLOSED else (S.REJECTED, S.WITHDRAWN)
    buttons = [
        InlineKeyboardButton(
            text=status_label(app.kind, status, locale),
            callback_data=f"{STATUS_PREFIX}{app.id}:{status}",
        )
        for status in (*ahead, *endings)
    ]
    rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
    if app.undo is not None:
        undo = f"{UNDO_PREFIX}{app.id}"
        rows.append([InlineKeyboardButton(text=t("app_undo", locale), callback_data=undo)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def today_text(todos: list[tuple[Application, Todo]], locale: str) -> str:
    lines = [t("todo_title", locale), ""]
    for app, todo in todos[:MAX_TODOS]:
        planned = app.next_step if todo.kind == "step" else None
        action = planned or t(f"todo_{todo.kind}", locale, days=todo.days)
        lines.append(f"• {app.company}: {action}")
    if len(todos) > MAX_TODOS:
        lines.append(t("todo_more", locale, count=len(todos) - MAX_TODOS))
    return "\n".join(lines)


def _not_linked(message: Message) -> str:
    return t("not_linked", message.from_user.language_code if message.from_user else None)


async def _add(message: Message, args: str | None, kind: ApplicationKind) -> None:
    async with get_sessionmaker()() as db:
        user = await accounts.user_by_chat(db, message.chat.id)
        if user is None:
            await message.answer(_not_linked(message))
            return
        locale = user.locale
        parts = [p.strip() for p in (args or "").split(";")]
        if len(parts) < 2 or not parts[0] or not parts[1]:
            await message.answer(t("add_usage", locale))
            return
        earlier = await applications.same_company(db, user.id, parts[0])
        pay = parse_pay(parts[2], locale) if len(parts) > 2 else {}
        app = await applications.create_application(
            db,
            user.id,
            kind=kind,
            company=parts[0][:200],
            title=parts[1][:200],
            source="Telegram-Bot" if kind == ApplicationKind.JOB else None,
            **pay,
        )
        await db.commit()
    text = t("add_done", locale)
    if earlier:
        text += "\n" + t("add_duplicate", locale, count=len(earlier))
    await message.answer(text)
    await message.answer(card_text(app, locale), reply_markup=card_keyboard(app, locale))


@router.message(Command("add"))
async def on_add(message: Message, command: CommandObject) -> None:
    await _add(message, command.args, ApplicationKind.JOB)


@router.message(Command("bid"))
async def on_bid(message: Message, command: CommandObject) -> None:
    await _add(message, command.args, ApplicationKind.FREELANCE)


@router.message(Command("applications"))
async def on_applications(message: Message) -> None:
    async with get_sessionmaker()() as db:
        user = await accounts.user_by_chat(db, message.chat.id)
        if user is None:
            await message.answer(_not_linked(message))
            return
        locale = user.locale
        found = await applications.list_applications(db, user.id)
    active = [a for a in found if a.status not in applications.CLOSED]
    if not active:
        await message.answer(t("apps_none", locale))
        return
    for app in active[:MAX_CARDS]:
        await message.answer(card_text(app, locale), reply_markup=card_keyboard(app, locale))
    if len(active) > MAX_CARDS:
        await message.answer(t("apps_more", locale, shown=MAX_CARDS, total=len(active)))


@router.message(Command("today"))
async def on_today(message: Message) -> None:
    async with get_sessionmaker()() as db:
        user = await accounts.user_by_chat(db, message.chat.id)
        if user is None:
            await message.answer(_not_linked(message))
            return
        locale = user.locale
        found = await applications.list_applications(db, user.id)
    todos = applications.todo_list(found, applications.today())
    await message.answer(today_text(todos, locale) if todos else t("todo_none", locale))


@router.callback_query(F.data.startswith(STATUS_PREFIX) | F.data.startswith(UNDO_PREFIX))
async def on_change(callback: CallbackQuery) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer()
        return
    data = callback.data or ""
    async with get_sessionmaker()() as db:
        user = await accounts.user_by_chat(db, message.chat.id)
        if user is None:
            await callback.answer()
            return
        locale = user.locale
        try:
            if data.startswith(UNDO_PREFIX):
                app_id = uuid.UUID(data.removeprefix(UNDO_PREFIX))
                app = await applications.undo_status(db, user.id, app_id)
            else:
                raw_id, _, status = data.removeprefix(STATUS_PREFIX).partition(":")
                app = await applications.set_status(db, user.id, uuid.UUID(raw_id), status)
            await db.commit()
        except (AccountError, ValueError):
            # Deleted or already changed on the website.
            await callback.answer(t("app_gone", locale))
            return
    await callback.answer(
        t("app_changed", locale, status=status_label(app.kind, app.status, locale))
    )
    try:
        await message.edit_text(card_text(app, locale), reply_markup=card_keyboard(app, locale))
    except TelegramBadRequest:
        pass  # pressed twice: the card already shows this status
