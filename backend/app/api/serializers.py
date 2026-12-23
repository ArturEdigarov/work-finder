from dataclasses import asdict
from datetime import UTC, date, datetime
from typing import Any

from app.api.schemas import (
    ApplicationDetailOut,
    ApplicationOut,
    CriteriaModel,
    SearchOut,
    UserOut,
    VacancyDetailOut,
    VacancyOut,
)
from app.db.models import Application, Match, User, VacancySearch
from app.domain.applications import today, todo_for
from app.domain.vacancies import MIN_SCORED_CHARS, SOURCE_LABELS, criteria_of, is_stuck
from app.pipeline.prefilter import Criteria


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        role=user.role,
        locale=user.locale,
        telegram_linked=user.telegram_chat_id is not None,
        created_at=user.created_at,
    )


def application_out(app: Application, now: date) -> ApplicationOut:
    return ApplicationOut.model_validate(_application_fields(app, now))


def application_detail_out(app: Application) -> ApplicationDetailOut:
    return ApplicationDetailOut.model_validate(
        _application_fields(app, today())
        | {
            "contact": app.contact,
            "notes": app.notes,
            "vacancy_text": app.vacancy_text,
            "fit_details": app.fit_details,
            "events": [{"status": e.status, "happened_on": e.happened_on} for e in app.events],
        }
    )


def _application_fields(app: Application, now: date) -> dict[str, Any]:
    todo = todo_for(app, now)
    computed = {"todo", "can_undo"}
    columns = [name for name in ApplicationOut.model_fields if name not in computed]
    return {name: getattr(app, name) for name in columns} | {
        "todo": {"kind": todo.kind, "days": todo.days} if todo else None,
        "can_undo": app.undo is not None,
    }


def search_out(search: VacancySearch | None, suggestion: Criteria) -> SearchOut:
    """The saved search, or a suggestion while nothing is saved."""
    criteria = criteria_of(search) if search else suggestion
    stuck = search is not None and is_stuck(search, datetime.now(UTC))
    return SearchOut.model_validate(
        {
            "saved": search is not None,
            "criteria": CriteriaModel.model_validate(asdict(criteria)),
            "enabled": search.enabled if search else True,
            "auto_score": search.auto_score if search else True,
            "status": "failed" if stuck else search.status if search else "idle",
            "error": "worker_silent" if stuck else search.error if search else None,
            "succeeded_at": search.succeeded_at if search else None,
        }
    )


def _vacancy_fields(match: Match, applied_before: int) -> dict[str, Any]:
    v = match.vacancy
    own = ("id", "status", "reason", "distance_km", "skills", "fit_pct", "fit_status")
    shared = (
        "title", "company", "location", "home_office", "job_types", "pay_min", "pay_max",
        "pay_period", "posted_on", "url",
    )  # fmt: skip
    return (
        {name: getattr(match, name) for name in own}
        | {name: getattr(v, name) for name in shared}
        | {
            "source": SOURCE_LABELS.get(v.source, v.source),
            "can_score": len(v.text or "") >= MIN_SCORED_CHARS,
            "applied_before": applied_before,
        }
    )


def vacancy_out(match: Match, applied_before: int) -> VacancyOut:
    return VacancyOut.model_validate(_vacancy_fields(match, applied_before))


def vacancy_detail_out(match: Match, applied_before: int) -> VacancyDetailOut:
    return VacancyDetailOut.model_validate(
        _vacancy_fields(match, applied_before)
        | {"text": match.vacancy.text, "fit_details": match.fit_details}
    )
