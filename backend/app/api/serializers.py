from datetime import date
from typing import Any

from app.api.schemas import ApplicationDetailOut, ApplicationOut, UserOut
from app.db.models import Application, User
from app.domain.applications import today, todo_for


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
