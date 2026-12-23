import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import CurrentUser, DbSession
from app.api.schemas import (
    ApplicationDetailOut,
    ApplicationIn,
    ApplicationOut,
    ApplicationStatsOut,
    ApplicationUpdateIn,
    CompanyIn,
    GoalIn,
    Kind,
    StatusIn,
)
from app.api.serializers import application_detail_out, application_out
from app.domain import application_stats, applications, scoring
from app.domain.accounts import AccountError
from app.domain.applications_export import XLSX, build_workbook
from app.workers.tasks import enqueue_score

router = APIRouter(prefix="/applications", tags=["applications"])


@asynccontextmanager
async def _domain_errors() -> AsyncIterator[None]:
    try:
        yield
    except AccountError as exc:
        code = status.HTTP_404_NOT_FOUND if exc.code == "application_not_found" else 422
        raise HTTPException(code, exc.code) from exc


@router.get("", response_model=list[ApplicationOut])
async def list_applications(
    user: CurrentUser, db: DbSession, kind: Kind | None = None
) -> list[ApplicationOut]:
    now = applications.today()
    apps = await applications.list_applications(db, user.id, kind)
    return [application_out(a, now) for a in apps]


@router.post("", response_model=ApplicationDetailOut, status_code=status.HTTP_201_CREATED)
async def create(body: ApplicationIn, user: CurrentUser, db: DbSession) -> ApplicationDetailOut:
    async with _domain_errors():
        app = await applications.create_application(db, user.id, **body.model_dump())
    await db.commit()
    return application_detail_out(app)


@router.get("/stats", response_model=ApplicationStatsOut)
async def stats(user: CurrentUser, db: DbSession, kind: Kind = "job") -> ApplicationStatsOut:
    now = applications.today()
    apps = await applications.list_applications(db, user.id)
    result = application_stats.compute([a for a in apps if a.kind == kind], kind, now)
    data = asdict(result)
    data["weeks"] = [{"start": start, "count": count} for start, count in result.weeks]
    return ApplicationStatsOut(
        kind=kind,
        weekly_goal=user.weekly_goal,
        sent_this_week=application_stats.sent_this_week(apps, now),
        **data,
    )


@router.put("/goal", status_code=status.HTTP_204_NO_CONTENT)
async def set_goal(body: GoalIn, user: CurrentUser, db: DbSession) -> None:
    await applications.set_weekly_goal(db, user, body.weekly_goal)
    await db.commit()


@router.post("/same-company", response_model=list[ApplicationOut])
async def same_company(body: CompanyIn, user: CurrentUser, db: DbSession) -> list[ApplicationOut]:
    """Earlier applications to this employer. POST keeps the name out of access logs."""
    now = applications.today()
    found = await applications.same_company(db, user.id, body.company)
    return [application_out(a, now) for a in found]


@router.get("/export.xlsx", response_class=Response, responses={200: {"content": {XLSX: {}}}})
async def export_xlsx(user: CurrentUser, db: DbSession) -> Response:
    now = applications.today()
    apps = await applications.list_applications(db, user.id)
    return Response(
        build_workbook(apps, user.locale, now),
        media_type=XLSX,
        headers={
            "Content-Disposition": f'attachment; filename="work-finder-{now.isoformat()}.xlsx"'
        },
    )


@router.get("/{application_id}", response_model=ApplicationDetailOut)
async def get_one(
    application_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> ApplicationDetailOut:
    async with _domain_errors():
        app = await applications.get_application(db, user.id, application_id)
    return application_detail_out(app)


@router.patch("/{application_id}", response_model=ApplicationDetailOut)
async def update(
    application_id: uuid.UUID, body: ApplicationUpdateIn, user: CurrentUser, db: DbSession
) -> ApplicationDetailOut:
    async with _domain_errors():
        app = await applications.update_application(
            db, user.id, application_id, body.model_dump(exclude_unset=True)
        )
    await db.commit()
    return application_detail_out(app)


@router.delete("/{application_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(application_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    async with _domain_errors():
        await applications.delete_application(db, user.id, application_id)
    await db.commit()


@router.post("/{application_id}/status", response_model=ApplicationDetailOut)
async def set_status(
    application_id: uuid.UUID, body: StatusIn, user: CurrentUser, db: DbSession
) -> ApplicationDetailOut:
    async with _domain_errors():
        app = await applications.set_status(db, user.id, application_id, body.status, body.on)
    await db.commit()
    return application_detail_out(app)


@router.post("/{application_id}/undo", response_model=ApplicationDetailOut)
async def undo(application_id: uuid.UUID, user: CurrentUser, db: DbSession) -> ApplicationDetailOut:
    async with _domain_errors():
        app = await applications.undo_status(db, user.id, application_id)
    await db.commit()
    return application_detail_out(app)


@router.post("/{application_id}/followed-up", response_model=ApplicationDetailOut)
async def followed_up(
    application_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> ApplicationDetailOut:
    async with _domain_errors():
        app = await applications.mark_followed_up(db, user.id, application_id)
    await db.commit()
    return application_detail_out(app)


@router.post(
    "/{application_id}/score",
    response_model=ApplicationDetailOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def score(
    application_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> ApplicationDetailOut:
    """Compare the vacancy text with the profile. Costs one `score` call."""
    async with _domain_errors():
        app = await scoring.request_score(db, user.id, application_id)
    await db.commit()
    await enqueue_score(app.id)
    return application_detail_out(app)
