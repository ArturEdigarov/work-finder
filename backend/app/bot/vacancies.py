"""Found vacancies in Telegram: the best new ones as cards with the same actions as on the
website. Criteria are edited on the website only: a form does not fit into a chat."""

import uuid

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.applications import format_pay
from app.bot.texts import t
from app.db.models import Match, MatchStatus
from app.db.session import get_sessionmaker
from app.domain import accounts, vacancies
from app.domain.accounts import AccountError

router = Router()

PREFIX = "vm:"  # vm:<match id>:<applied | saved | skip | restore>
MAX_CARDS = 5


def card_text(match: Match, locale: str) -> str:
    v = match.vacancy
    place = " · ".join(
        part
        for part in (v.location, f"{match.distance_km} km" if match.distance_km else None)
        if part
    )
    lines = [v.title, " · ".join(p for p in (v.company or "?", place) if p)]
    lines.append(format_pay(v.pay_min, v.pay_max, "EUR", v.pay_period or "month", locale) or "💶 ?")
    if match.fit_pct is not None:
        lines.append(t("vac_fit", locale, pct=match.fit_pct))
    elif match.skills:
        lines.append(t("vac_skills", locale, skills=", ".join(match.skills[:6])))
    return "\n".join([*lines, v.url])


def card_keyboard(match: Match, locale: str) -> InlineKeyboardMarkup | None:
    def button(key: str, action: str) -> InlineKeyboardButton:
        return InlineKeyboardButton(
            text=t(key, locale), callback_data=f"{PREFIX}{match.id}:{action}"
        )

    if match.status == MatchStatus.TAKEN:
        return None
    if match.status == MatchStatus.SKIPPED:
        return InlineKeyboardMarkup(inline_keyboard=[[button("vac_restore", "restore")]])
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [button("vac_applied", "applied"), button("vac_save", "saved")],
            [button("vac_skip", "skip")],
        ]
    )


@router.message(Command("jobs"))
async def on_jobs(message: Message) -> None:
    async with get_sessionmaker()() as db:
        user = await accounts.user_by_chat(db, message.chat.id)
        if user is None:
            language = message.from_user.language_code if message.from_user else None
            await message.answer(t("not_linked", language))
            return
        locale = user.locale
        search = await vacancies.get_search(db, user.id)
        found = (await vacancies.list_matches(db, user.id)).new
    if search is None:
        await message.answer(t("vac_not_set_up", locale))
        return
    if not found:
        await message.answer(t("vac_none", locale))
        return
    for match in found[:MAX_CARDS]:
        await message.answer(card_text(match, locale), reply_markup=card_keyboard(match, locale))
    if len(found) > MAX_CARDS:
        await message.answer(t("vac_more", locale, shown=MAX_CARDS, total=len(found)))


@router.callback_query(F.data.startswith(PREFIX))
async def on_action(callback: CallbackQuery) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer()
        return
    raw_id, _, action = (callback.data or "").removeprefix(PREFIX).partition(":")
    async with get_sessionmaker()() as db:
        user = await accounts.user_by_chat(db, message.chat.id)
        if user is None:
            await callback.answer()
            return
        locale = user.locale
        try:
            match_id = uuid.UUID(raw_id)
            if action == "skip":
                await vacancies.skip(db, user.id, match_id)
            elif action == "restore":
                await vacancies.restore(db, user.id, match_id)
            elif action in ("applied", "saved"):
                await vacancies.take(db, user.id, match_id, action)
            match = await vacancies.get_match(db, user.id, match_id)
            await db.commit()
        except (AccountError, ValueError):
            await callback.answer(t("vac_gone", locale))
            return
    await callback.answer(t(f"vac_done_{action}", locale))
    try:
        await message.edit_reply_markup(reply_markup=card_keyboard(match, locale))
    except TelegramBadRequest:
        pass  # pressed twice
