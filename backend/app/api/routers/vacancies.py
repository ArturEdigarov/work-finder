import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUser, DbSession
from app.api.schemas import (
    SearchIn,
    SearchOut,
    TakeIn,
    TakenOut,
    VacancyDetailOut,
    VacancyListsOut,
)
from app.api.serializers import search_out, vacancy_detail_out, vacancy_out
from app.db.models import Match
from app.domain import vacancies
from app.domain.accounts import AccountError
from app.domain.profile import get_profile
from app.pipeline.prefilter import Criteria
from app.workers.tasks import enqueue_match_score, enqueue_search

router = APIRouter(prefix="/vacancies", tags=["vacancies"])


@asynccontextmanager
async def _domain_errors() -> AsyncIterator[None]:
    try:
        yield
    except AccountError as exc:
        code = status.HTTP_404_NOT_FOUND if exc.code == "vacancy_not_found" else 422
        raise HTTPException(code, exc.code) from exc


@router.get("", response_model=VacancyListsOut)
async def list_vacancies(user: CurrentUser, db: DbSession) -> VacancyListsOut:
    lists = await vacancies.list_matches(db, user.id)
    companies = await vacancies.applied_companies(db, user.id)

    def out(matches: list[Match]) -> list[object]:
        return [vacancy_out(m, vacancies.times_applied(companies, m)) for m in matches]

    return VacancyListsOut.model_validate(
        {
            "new": out(lists.new),
            "skipped": out(lists.skipped),
            "filtered": out(lists.filtered),
        }
    )


async def _search_out(user: CurrentUser, db: DbSession) -> SearchOut:
    search = await vacancies.get_search(db, user.id)
    return search_out(search, vacancies.suggest_criteria(await get_profile(db, user.id)))


@router.get("/search", response_model=SearchOut)
async def get_search(user: CurrentUser, db: DbSession) -> SearchOut:
    return await _search_out(user, db)


@router.put("/search", response_model=SearchOut)
async def save_search(body: SearchIn, user: CurrentUser, db: DbSession) -> SearchOut:
    """Save the criteria and search with them right away."""
    async with _domain_errors():
        await vacancies.save_search(
            db,
            user.id,
            Criteria(**body.criteria.model_dump()),
            enabled=body.enabled,
            auto_score=body.auto_score,
        )
        await vacancies.request_search(db, user.id)
    await db.commit()
    await enqueue_search(user.id)
    return await _search_out(user, db)


@router.post("/search", response_model=SearchOut, status_code=status.HTTP_202_ACCEPTED)
async def search_now(user: CurrentUser, db: DbSession) -> SearchOut:
    async with _domain_errors():
        await vacancies.request_search(db, user.id)
    await db.commit()
    await enqueue_search(user.id)
    return await _search_out(user, db)


async def _detail(db: DbSession, user: CurrentUser, match: Match) -> VacancyDetailOut:
    companies = await vacancies.applied_companies(db, user.id)
    return vacancy_detail_out(match, vacancies.times_applied(companies, match))


@router.get("/{match_id}", response_model=VacancyDetailOut)
async def get_one(match_id: uuid.UUID, user: CurrentUser, db: DbSession) -> VacancyDetailOut:
    async with _domain_errors():
        match = await vacancies.get_match(db, user.id, match_id)
    return await _detail(db, user, match)


@router.post("/{match_id}/skip", response_model=VacancyDetailOut)
async def skip(match_id: uuid.UUID, user: CurrentUser, db: DbSession) -> VacancyDetailOut:
    async with _domain_errors():
        match = await vacancies.skip(db, user.id, match_id)
    await db.commit()
    return await _detail(db, user, match)


@router.post("/{match_id}/restore", response_model=VacancyDetailOut)
async def restore(match_id: uuid.UUID, user: CurrentUser, db: DbSession) -> VacancyDetailOut:
    async with _domain_errors():
        match = await vacancies.restore(db, user.id, match_id)
    await db.commit()
    return await _detail(db, user, match)


@router.post("/{match_id}/take", response_model=TakenOut, status_code=status.HTTP_201_CREATED)
async def take(match_id: uuid.UUID, body: TakeIn, user: CurrentUser, db: DbSession) -> TakenOut:
    """Copy the vacancy into the applications."""
    async with _domain_errors():
        app = await vacancies.take(db, user.id, match_id, body.status)
    await db.commit()
    return TakenOut(application_id=app.id)


@router.post(
    "/{match_id}/score", response_model=VacancyDetailOut, status_code=status.HTTP_202_ACCEPTED
)
async def score(match_id: uuid.UUID, user: CurrentUser, db: DbSession) -> VacancyDetailOut:
    """Compare with the profile now. Costs one `score` call."""
    async with _domain_errors():
        match = await vacancies.request_match_score(db, user.id, match_id)
    await db.commit()
    await enqueue_match_score(match.id)
    return await _detail(db, user, match)
