"""Application tracker: what the user sent, what came back, what to do next.

Shared by the HTTP API and the Telegram bot. Functions flush but never commit — the
caller owns the transaction. Statistics live in `application_stats`.
"""

import re
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, Literal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import (
    Application,
    ApplicationEvent,
    ApplicationKind,
    User,
)
from app.db.models import ApplicationStatus as S
from app.domain.accounts import AccountError

# Funnel stages in order. "saved" comes before the funnel; "rejected"/"withdrawn" end it.
PIPELINE: dict[str, tuple[S, ...]] = {
    ApplicationKind.JOB: (S.APPLIED, S.REPLIED, S.INTERVIEW, S.OFFER, S.ACCEPTED),
    ApplicationKind.FREELANCE: (S.APPLIED, S.VIEWED, S.REPLIED, S.INTERVIEW, S.ACCEPTED),
}
CLOSED = frozenset({S.ACCEPTED, S.REJECTED, S.WITHDRAWN})

FOLLOW_UP_DAYS = 7  # a polite reminder after a week of silence
STALE_DAYS = {ApplicationKind.JOB: 30, ApplicationKind.FREELANCE: 14}
PREPARE_DAYS = 3  # start preparing this many days before the interview

MAX_APPLICATIONS = 5000

TodoKind = Literal["decide", "prepare", "answer", "step", "follow_up", "stale"]


@dataclass(frozen=True)
class Todo:
    kind: TodoKind
    days: int | None = None  # silence in days (follow_up / stale)


def today() -> date:
    return datetime.now(UTC).astimezone(ZoneInfo(get_settings().timezone)).date()


def allowed_statuses(kind: str) -> tuple[S, ...]:
    return (S.SAVED, *PIPELINE[kind], S.REJECTED, S.WITHDRAWN)


def _check_url(url: str | None) -> None:
    # The site renders it as a link: only http(s), never `javascript:`.
    if url is None:
        return
    try:
        parts = urlsplit(url)
    except ValueError as exc:
        raise AccountError("invalid_url") from exc
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise AccountError("invalid_url")


def _validate(app: Application) -> None:
    if not app.company or not app.title:
        raise AccountError("company_and_title_required")
    _check_url(app.url)
    if app.pay_min is not None and app.pay_max is not None and app.pay_min > app.pay_max:
        raise AccountError("pay_range_invalid")


async def list_applications(
    db: AsyncSession, user_id: uuid.UUID, kind: str | None = None
) -> list[Application]:
    query = select(Application).where(Application.user_id == user_id)
    if kind is not None:
        query = query.where(Application.kind == kind)
    return list((await db.scalars(query.order_by(Application.created_at.desc()))).all())


async def get_application(
    db: AsyncSession, user_id: uuid.UUID, application_id: uuid.UUID
) -> Application:
    app = await db.scalar(
        select(Application).where(Application.id == application_id, Application.user_id == user_id)
    )
    if app is None:
        raise AccountError("application_not_found")
    return app


def _add_event(app: Application, status: str, on: date) -> None:
    app.events.append(ApplicationEvent(status=status, happened_on=on, created_at=datetime.now(UTC)))
    app.status = status


async def create_application(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    kind: str,
    status: str = S.APPLIED,
    status_on: date | None = None,
    applied_on: date | None = None,
    **fields: Any,
) -> Application:
    """`status_on` is when `status` was reached — for applications entered afterwards."""
    if status not in allowed_statuses(kind):
        raise AccountError("status_not_allowed")
    if len(await list_applications(db, user_id)) >= MAX_APPLICATIONS:
        raise AccountError("too_many_applications")
    now = today()
    app = Application(
        user_id=user_id, kind=kind, status=S.SAVED, currency="EUR", pay_period="month", events=[]
    )
    _assign(app, fields)
    _validate(app)
    if status == S.SAVED:
        _add_event(app, S.SAVED, now)
    else:
        app.applied_on = applied_on or min(status_on or now, now)
        if app.applied_on > now:
            raise AccountError("date_in_future")
        _add_event(app, S.APPLIED, app.applied_on)
        if status != S.APPLIED:
            _change(app, status, status_on or now)
    db.add(app)
    await db.flush()
    return app


def _assign(app: Application, fields: dict[str, Any]) -> None:
    for key, value in fields.items():
        if isinstance(value, str):
            value = value.strip() or None
        setattr(app, key, value)
    if fields.get("fit_pct") is not None:
        app.fit_source, app.fit_status, app.fit_details = "manual", None, None


async def update_application(
    db: AsyncSession, user_id: uuid.UUID, application_id: uuid.UUID, fields: dict[str, Any]
) -> Application:
    app = await get_application(db, user_id, application_id)
    fields = dict(fields)
    if fields.get("fit_pct", app.fit_pct) == app.fit_pct:
        fields.pop("fit_pct", None)  # unchanged: keep Claude's explanation
    elif fields["fit_pct"] is None:
        app.fit_source, app.fit_status, app.fit_details = None, None, None
    applied_on = fields.pop("applied_on", None)
    _assign(app, fields)
    _validate(app)
    if applied_on is not None and applied_on != app.applied_on:
        _move_applied(app, applied_on)
    await db.flush()
    return app


def _move_applied(app: Application, on: date) -> None:
    if app.applied_on is None:
        raise AccountError("not_applied_yet")
    if on > today():
        raise AccountError("date_in_future")
    if any(e.happened_on < on for e in app.events if e.status not in (S.SAVED, S.APPLIED)):
        raise AccountError("status_before_applied")
    for event in app.events:
        if event.status == S.APPLIED:
            event.happened_on = on
    app.applied_on = on
    app.undo = None


async def delete_application(
    db: AsyncSession, user_id: uuid.UUID, application_id: uuid.UUID
) -> None:
    await db.delete(await get_application(db, user_id, application_id))
    await db.flush()


def _change(app: Application, status: str, on: date) -> None:
    if on > today():
        raise AccountError("date_in_future")
    if status == S.SAVED:
        # Back to "not sent": the application never happened.
        app.events = []
        app.applied_on = None
    elif app.applied_on is None:
        app.applied_on = on
        if status != S.APPLIED:
            _add_event(app, S.APPLIED, on)
    elif on < app.applied_on:
        raise AccountError("status_before_applied")

    pipeline = PIPELINE[app.kind]
    if status in pipeline:
        # Moving back corrects a wrong click: later stages and the ending did not happen.
        dropped = {*pipeline[pipeline.index(S(status)) :], S.REJECTED, S.WITHDRAWN} - {S.APPLIED}
        app.events = [e for e in app.events if e.status not in dropped]
    app.followed_up_on = None
    if status == S.APPLIED and any(e.status == S.APPLIED for e in app.events):
        app.status = S.APPLIED
        return
    _add_event(app, status, on)


def _snapshot(app: Application) -> dict[str, Any]:
    return {
        "status": app.status,
        "applied_on": app.applied_on.isoformat() if app.applied_on else None,
        "followed_up_on": app.followed_up_on.isoformat() if app.followed_up_on else None,
        "events": [
            [e.status, e.happened_on.isoformat(), e.created_at.isoformat()] for e in app.events
        ],
    }


async def set_status(
    db: AsyncSession,
    user_id: uuid.UUID,
    application_id: uuid.UUID,
    status: str,
    on: date | None = None,
) -> Application:
    app = await get_application(db, user_id, application_id)
    if status not in allowed_statuses(app.kind):
        raise AccountError("status_not_allowed")
    if status != app.status:
        before = _snapshot(app)
        _change(app, status, on or today())
        app.undo = before
        await db.flush()
    return app


async def undo_status(
    db: AsyncSession, user_id: uuid.UUID, application_id: uuid.UUID
) -> Application:
    """Restore the history as it was before the last status change."""
    app = await get_application(db, user_id, application_id)
    before = app.undo
    if before is None:
        raise AccountError("nothing_to_undo")

    def day(value: str | None) -> date | None:
        return date.fromisoformat(value) if value else None

    app.events = [
        ApplicationEvent(
            status=status,
            happened_on=date.fromisoformat(on),
            created_at=datetime.fromisoformat(created),
        )
        for status, on, created in before["events"]
    ]
    app.status = before["status"]
    app.applied_on = day(before["applied_on"])
    app.followed_up_on = day(before["followed_up_on"])
    app.undo = None
    await db.flush()
    return app


async def mark_followed_up(
    db: AsyncSession, user_id: uuid.UUID, application_id: uuid.UUID
) -> Application:
    app = await get_application(db, user_id, application_id)
    app.followed_up_on = today()
    await db.flush()
    return app


# --- what to do next ----------------------------------------------------------------------


def todo_for(app: Application, now: date) -> Todo | None:
    """The one next action for an application, or None when there is nothing to do."""
    if app.status in CLOSED or app.status == S.SAVED:
        due = app.status == S.SAVED and app.next_step_on is not None and app.next_step_on <= now
        return Todo("step") if due else None
    if app.next_step_on is not None and app.next_step_on >= now:
        # The user planned something: stay quiet until then (interviews need preparation).
        days_left = (app.next_step_on - now).days
        if app.status == S.INTERVIEW and days_left <= PREPARE_DAYS:
            return Todo("prepare")
        return Todo("step") if days_left == 0 else None
    if app.next_step_on is not None and app.next_step:
        return Todo("step")  # overdue
    if app.status == S.OFFER:
        return Todo("decide")
    if app.status == S.INTERVIEW:
        return Todo("prepare")
    if app.status == S.REPLIED:
        return Todo("answer")

    last = max((e.happened_on for e in app.events), default=now)
    silence = (now - last).days
    if silence >= STALE_DAYS[ApplicationKind(app.kind)]:
        return Todo("stale", silence)
    # Marketplaces do not let freelancers write before the client replies.
    can_write = app.kind == ApplicationKind.JOB
    if can_write and silence >= FOLLOW_UP_DAYS and app.followed_up_on is None:
        return Todo("follow_up", silence)
    return None


TODO_ORDER: tuple[TodoKind, ...] = ("decide", "prepare", "answer", "step", "follow_up", "stale")


def todo_list(apps: list[Application], now: date) -> list[tuple[Application, Todo]]:
    found = [(a, t) for a in apps if (t := todo_for(a, now)) is not None]
    return sorted(found, key=lambda x: (TODO_ORDER.index(x[1].kind), -(x[1].days or 0)))


# --- duplicates ---------------------------------------------------------------------------

_LEGAL_FORMS = re.compile(
    r"\b(gmbh|ag|se|kg|kgaa|ohg|ug|gbr|e\.?\s?v|ltd|llc|inc|corp|co|mbh|haftungsbeschränkt)\b\.?"
)


def normalize_company(name: str) -> str:
    """ "Muster GmbH & Co. KG" and "muster" are the same employer."""
    lowered = name.casefold()
    stripped = re.sub(r"[\W_]+", " ", _LEGAL_FORMS.sub(" ", lowered)).strip()
    return stripped or lowered.strip()


async def same_company(db: AsyncSession, user_id: uuid.UUID, company: str) -> list[Application]:
    wanted = normalize_company(company)
    if not wanted:
        return []
    apps = await list_applications(db, user_id)
    return [a for a in apps if normalize_company(a.company) == wanted]


async def set_weekly_goal(db: AsyncSession, user: User, goal: int) -> None:
    user.weekly_goal = goal
    await db.flush()


async def export_applications(db: AsyncSession, user_id: uuid.UUID) -> list[dict[str, Any]]:
    """GDPR export: every column plus the status history."""

    def plain(value: Any) -> Any:
        if value is None or isinstance(value, str | int | dict):
            return value
        return value.isoformat() if isinstance(value, date) else str(value)

    skipped = {"id", "user_id", "undo"}
    columns = [a.key for a in Application.__mapper__.column_attrs if a.key not in skipped]
    return [
        {c: plain(getattr(app, c)) for c in columns}
        | {"history": [{"status": e.status, "date": e.happened_on.isoformat()} for e in app.events]}
        for app in await list_applications(db, user_id)
    ]
