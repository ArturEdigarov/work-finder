"""Background tasks. LLM tasks use `retry=llm_retry` so limits/pauses reschedule them.

Tasks are thin: load ids → call a domain service. Business logic lives in `app/domain`,
so the API, the bot and the worker share it.
"""

import uuid
from datetime import UTC, datetime

import httpx
import structlog
from procrastinate.exceptions import AlreadyEnqueued

from app.bot.notifier import notify_profile_ready, send_daily_reminders
from app.db.session import get_sessionmaker
from app.domain import profile, scoring, vacancies
from app.llm.gate import get_gate
from app.sources.bundesagentur import BundesagenturSource
from app.workers.queue import queue_app
from app.workers.retry import llm_retry

log = structlog.get_logger()


@queue_app.task(name="parse_cv", retry=llm_retry)
async def parse_cv(user_id: str) -> None:
    uid = uuid.UUID(user_id)
    if await profile.run_cv_parse(get_sessionmaker(), get_gate(), uid):
        try:
            await notify_profile_ready(get_sessionmaker(), uid)
        except Exception:
            # The profile is saved; a lost Telegram message must not fail (and re-run) the parse.
            log.exception("profile_ready_notify_failed", user_id=user_id)


async def enqueue_parse_cv(user_id: uuid.UUID) -> None:
    """At most one *queued* parse per user (queueing_lock) — it reads the current CV anyway —
    and parses of one profile never run concurrently (lock)."""
    try:
        await parse_cv.configure(
            queueing_lock=f"parse_cv:{user_id}", lock=f"profile:{user_id}"
        ).defer_async(user_id=str(user_id))
    except AlreadyEnqueued:
        pass


@queue_app.task(name="score_application", retry=llm_retry)
async def score_application(application_id: str) -> None:
    await scoring.run_fit_score(get_sessionmaker(), get_gate(), uuid.UUID(application_id))


async def enqueue_score(application_id: uuid.UUID) -> None:
    try:
        await score_application.configure(
            queueing_lock=f"score:{application_id}", lock=f"application:{application_id}"
        ).defer_async(application_id=str(application_id))
    except AlreadyEnqueued:
        pass


@queue_app.task(name="score_match", retry=llm_retry)
async def score_match(match_id: str) -> None:
    await scoring.run_match_score(get_sessionmaker(), get_gate(), uuid.UUID(match_id))


async def enqueue_match_score(match_id: uuid.UUID) -> None:
    try:
        await score_match.configure(
            queueing_lock=f"score_match:{match_id}", lock=f"match:{match_id}"
        ).defer_async(match_id=str(match_id))
    except AlreadyEnqueued:
        pass


@queue_app.task(name="search_vacancies")
async def search_vacancies(user_id: str) -> None:
    uid = uuid.UUID(user_id)
    async with httpx.AsyncClient(timeout=20, headers={"User-Agent": "work-service"}) as client:
        if not await vacancies.run_search(get_sessionmaker(), BundesagenturSource(client), uid):
            return
    async with get_sessionmaker()() as db:
        chosen = await vacancies.pick_for_scoring(db, get_gate(), uid)
        await db.commit()
    for match_id in chosen:
        await enqueue_match_score(match_id)


async def enqueue_search(user_id: uuid.UUID) -> None:
    """One search at a time for the whole service (lock): sites see a single polite client."""
    try:
        await search_vacancies.configure(
            queueing_lock=f"search:{user_id}", lock="vacancy_sources"
        ).defer_async(user_id=str(user_id))
    except AlreadyEnqueued:
        pass


@queue_app.periodic(cron="*/20 * * * *")
@queue_app.task(name="scheduled_searches", queueing_lock="scheduled_searches")
async def scheduled_searches(timestamp: int) -> None:
    """Looks often, searches rarely: a laptop that was asleep catches up after waking."""
    async with get_sessionmaker()() as db:
        due = await vacancies.due_users(db, datetime.now(UTC))
        for user_id in due:
            await vacancies.request_search(db, user_id)
        await db.commit()
    for user_id in due:
        await enqueue_search(user_id)


@queue_app.periodic(cron="*/30 * * * *")
@queue_app.task(name="daily_reminders", queueing_lock="daily_reminders")
async def daily_reminders(timestamp: int) -> None:
    """Runs twice an hour but writes to each user at most once a day: a laptop that slept
    through the morning still sends the list after waking up."""
    await send_daily_reminders(get_sessionmaker())
