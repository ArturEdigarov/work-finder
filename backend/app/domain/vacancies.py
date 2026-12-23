"""Vacancy search: criteria → sources → prefilter → matches the user can act on.

Shared by the HTTP API, the bot and the worker. Functions that take `db` flush but never
commit; `run_search` owns its transactions because it waits for the network in between.
"""

import uuid
from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Application,
    ApplicationKind,
    ApplicationStatus,
    FitStatus,
    Match,
    MatchStatus,
    Profile,
    SearchStatus,
    User,
    Vacancy,
    VacancySearch,
)
from app.domain.accounts import AccountError
from app.domain.applications import create_application, list_applications, normalize_company
from app.domain.profile import SessionFactory, get_profile
from app.llm.gate import LLMGate
from app.llm.provider import LLMKind
from app.pipeline.prefilter import Candidate, Criteria, Verdict, evaluate, skill_names
from app.sources.base import JobSource, Point, RawVacancy, SourceError, SourceQuery

log = structlog.get_logger()

SEARCH_EVERY = timedelta(hours=6)
RETRY_AFTER = timedelta(hours=1)
# A crashed or missing worker must not leave the page on "searching…" forever.
STUCK_AFTER = timedelta(minutes=15)
MAX_TEXTS_PER_RUN = 60  # one request per text; the rest follow in the next run
CLOSED_AFTER = timedelta(days=2)  # not in the results any more: taken offline
KEEP_UNSEEN = timedelta(days=60)
MAX_VACANCY_TEXT = 20_000
MAX_LISTED = 200

MIN_SCORED_CHARS = 150
MIN_AUTO_SCORE = 30  # below this the words hardly overlap: not worth an LLM call
# "Software Developer" in the title alone is not a sign: with enough skills in the profile,
# at least this many must be in the text. Short profiles are not held back.
MIN_AUTO_SKILLS, ENOUGH_SKILLS = 2, 5
AUTO_SHARE = 0.7  # of the daily cap; the rest stays for requests made by hand

SOURCE_LABELS = {"arbeitsagentur": "Arbeitsagentur"}


# --- criteria ------------------------------------------------------------------------------


def _searchable(name: str) -> bool:
    """Job sites need a title such as "Koch", not a sentence, and only Latin letters."""
    letters = [ch for ch in name if ch.isalpha()]
    return (
        bool(letters)
        and all(ord(ch) < 0x250 for ch in letters)
        and len(name) <= 60
        and len(name.split()) <= 5
    )


def _names(profile: Profile, type_: str, key: str = "name") -> list[str]:
    return [str(f["value"].get(key) or "").strip() for f in _facts(profile) if f["type"] == type_]


def _facts(profile: Profile | None) -> list[dict[str, Any]]:
    return list(profile.facts) if profile else []


def suggest_criteria(profile: Profile | None) -> Criteria:
    """A starting point from the CV. The user checks it before the first search."""
    if profile is None:
        return Criteria(roles=[])
    wanted = [r for r in _names(profile, "desired_role") if _searchable(r)]
    known = [*_names(profile, "profession"), *_names(profile, "experience", "title")[:2]]
    roles = wanted or [r for r in known if _searchable(r)]
    cities = _names(profile, "location", "city") + _names(profile, "location", "postcode")
    return Criteria(
        roles=list(dict.fromkeys(roles))[:5],
        location=next((c for c in cities if c), None),
        job_types=["full_time", "part_time"],
    )


async def get_search(db: AsyncSession, user_id: uuid.UUID) -> VacancySearch | None:
    return await db.scalar(select(VacancySearch).where(VacancySearch.user_id == user_id))


def criteria_of(search: VacancySearch) -> Criteria:
    return Criteria(**search.criteria)


def _clean(words: list[str]) -> list[str]:
    return list(dict.fromkeys(w.strip() for w in words if w.strip()))


async def save_search(
    db: AsyncSession, user_id: uuid.UUID, criteria: Criteria, *, enabled: bool, auto_score: bool
) -> VacancySearch:
    data = asdict(criteria) | {
        "roles": _clean(criteria.roles),
        "exclude": _clean(criteria.exclude),
        "location": (criteria.location or "").strip() or None,
    }
    if not data["roles"]:
        raise AccountError("roles_required")
    if not data["location"] and not criteria.remote:
        raise AccountError("location_required")
    search = await get_search(db, user_id)
    if search is None:
        search = VacancySearch(user_id=user_id, status=SearchStatus.IDLE)
        db.add(search)
    search.criteria, search.enabled, search.auto_score = data, enabled, auto_score
    await db.flush()
    return search


async def request_search(db: AsyncSession, user_id: uuid.UUID) -> VacancySearch:
    """The caller commits and enqueues `search_vacancies`."""
    search = await get_search(db, user_id)
    if search is None:
        raise AccountError("search_not_set_up")
    search.status, search.error = SearchStatus.QUEUED, None
    search.attempted_at = datetime.now(UTC)
    await db.flush()
    return search


def is_stuck(search: VacancySearch, now: datetime) -> bool:
    busy = search.status in (SearchStatus.QUEUED, SearchStatus.RUNNING)
    return busy and (search.attempted_at is None or now - search.attempted_at > STUCK_AFTER)


def is_due(search: VacancySearch, now: datetime) -> bool:
    if not search.enabled:
        return False
    fresh = search.succeeded_at is not None and now - search.succeeded_at < SEARCH_EVERY
    tried = search.attempted_at is not None and now - search.attempted_at < RETRY_AFTER
    return not fresh and not tried


async def due_users(db: AsyncSession, now: datetime) -> list[uuid.UUID]:
    searches = await db.scalars(select(VacancySearch).where(VacancySearch.enabled))
    return [s.user_id for s in searches if is_due(s, now)]


# --- running a search ----------------------------------------------------------------------


async def _collect(
    source: JobSource, criteria: Criteria
) -> tuple[dict[str, RawVacancy], Point | None]:
    found: dict[str, RawVacancy] = {}
    center: Point | None = None
    for role in criteria.roles:
        if criteria.location:
            query = SourceQuery(role, criteria.location, criteria.radius_km)
            result = await source.search(query)
            center = center or result.center
            found |= {v.external_id: v for v in result.vacancies}
        if criteria.remote:
            country = await source.search(SourceQuery(role, None))
            remote = {v.external_id: v for v in country.vacancies if v.home_office}
            found = remote | found
    return found, center


async def _store(
    db: AsyncSession, source: str, found: Iterable[RawVacancy], now: datetime
) -> list[Vacancy]:
    raw = {v.external_id: v for v in found}
    query = select(Vacancy).where(Vacancy.source == source, Vacancy.external_id.in_(raw))
    known = {v.external_id: v for v in await db.scalars(query)}
    stored = []
    for external_id, item in raw.items():
        vacancy = known.get(external_id)
        if vacancy is None:
            vacancy = Vacancy(id=uuid.uuid4(), source=source)
            db.add(vacancy)
        for key, value in asdict(item).items():
            setattr(vacancy, key, value)
        vacancy.points = [list(p) for p in item.points]
        vacancy.last_seen_at = now
        stored.append(vacancy)
    await db.flush()
    return stored


async def _user_matches(db: AsyncSession, user_id: uuid.UUID) -> list[Match]:
    query = select(Match).where(Match.user_id == user_id).order_by(Match.created_at, Match.id)
    return list((await db.scalars(query)).all())


def _candidate(v: Vacancy) -> Candidate:
    return Candidate(
        title=v.title,
        occupation=v.occupation,
        text=v.text,
        points=[(p[0], p[1]) for p in v.points],
        home_office=v.home_office,
        job_types=v.job_types,
        pay_min=v.pay_min,
        pay_max=v.pay_max,
        pay_period=v.pay_period,
    )


def _same_job(v: Vacancy) -> tuple[str, str, str]:
    """Agencies and partner boards publish one job several times."""
    title = " ".join(v.title.casefold().split())
    return normalize_company(v.company or v.external_id), title, v.location or ""


def _apply(match: Match, verdict: Verdict) -> None:
    match.keyword_score = verdict.score
    match.distance_km = verdict.distance_km
    match.skills = verdict.skills
    match.reason = verdict.reason
    match.status = MatchStatus.FILTERED if verdict.reason else MatchStatus.NEW


def _judge(
    matches: list[Match], criteria: Criteria, skills: list[str], center: Point | None
) -> None:
    """(Re)apply the criteria to everything the user has not decided on yet."""
    decided = (MatchStatus.SKIPPED, MatchStatus.TAKEN)
    seen = {_same_job(m.vacancy) for m in matches if m.status in decided}
    for match in matches:
        if match.status in decided:
            continue
        _apply(match, evaluate(criteria, _candidate(match.vacancy), skills, center))
        if match.status == MatchStatus.NEW:
            job = _same_job(match.vacancy)
            if job in seen:
                match.status, match.reason = MatchStatus.FILTERED, "duplicate"
            seen.add(job)


async def _fail(session_factory: SessionFactory, user_id: uuid.UUID, code: str) -> None:
    async with session_factory() as db:
        search = await get_search(db, user_id)
        if search is not None:
            search.status, search.error = SearchStatus.FAILED, code
            await db.commit()


async def run_search(
    session_factory: SessionFactory, source: JobSource, user_id: uuid.UUID
) -> bool:
    """Called by the `search_vacancies` task. A failure is stored for the page to show."""
    try:
        return await _run_search(session_factory, source, user_id)
    except SourceError as exc:
        log.warning("vacancy_search_failed", user_id=str(user_id), error=str(exc))
        await _fail(session_factory, user_id, exc.code)
        return False
    except Exception:
        await _fail(session_factory, user_id, "search_failed")
        raise


async def _run_search(
    session_factory: SessionFactory, source: JobSource, user_id: uuid.UUID
) -> bool:
    async with session_factory() as db:
        search = await get_search(db, user_id)
        if search is None:
            return False
        search.status, search.error = SearchStatus.RUNNING, None
        search.attempted_at = datetime.now(UTC)
        criteria = criteria_of(search)
        skills = skill_names(_skills(await get_profile(db, user_id)))
        await db.commit()

    found, center = await _collect(source, criteria)
    now = datetime.now(UTC)

    async with session_factory() as db:
        stored = await _store(db, source.kind, found.values(), now)
        matched = {m.vacancy_id for m in await _user_matches(db, user_id)}
        db.add_all(
            Match(id=uuid.uuid4(), user_id=user_id, vacancy=v, skills=[], status=MatchStatus.NEW)
            for v in stored
            if v.id not in matched
        )
        await db.flush()
        matches = await _user_matches(db, user_id)
        _judge(matches, criteria, skills, center)
        current = {v.id for v in stored}
        missing = [
            m
            for m in matches
            if m.status == MatchStatus.NEW and m.vacancy.text is None and m.vacancy_id in current
        ]
        missing.sort(key=lambda m: -m.keyword_score)
        wanted = [(m.vacancy_id, m.vacancy.external_id) for m in missing[:MAX_TEXTS_PER_RUN]]
        await db.commit()

    texts = {vid: await source.description(external_id) for vid, external_id in wanted}

    async with session_factory() as db:
        matches = await _user_matches(db, user_id)
        for match in matches:
            if match.vacancy_id in texts:
                text = texts[match.vacancy_id]
                if text is None:  # taken offline between the two requests
                    match.vacancy.last_seen_at = now - CLOSED_AFTER - timedelta(seconds=1)
                else:
                    match.vacancy.text = text[:MAX_VACANCY_TEXT]
        _judge(matches, criteria, skills, center)
        search = await get_search(db, user_id)
        if search is not None:
            # Criteria saved meanwhile have queued their own search: keep that status.
            if search.status == SearchStatus.RUNNING:
                search.status = SearchStatus.IDLE
            search.succeeded_at = now
        await _forget_old(db, now)
        await db.commit()
        passed = sum(m.status == MatchStatus.NEW for m in matches)
    log.info(
        "vacancies_found", user_id=str(user_id), found=len(found), texts=len(texts), passed=passed
    )
    return True


async def _forget_old(db: AsyncSession, now: datetime) -> None:
    """Retention: applications keep their own copy of the text."""
    await db.execute(delete(Vacancy).where(Vacancy.last_seen_at < now - KEEP_UNSEEN))


def _skills(profile: Profile | None) -> list[str]:
    return _names(profile, "skill") if profile else []


# --- what the user sees --------------------------------------------------------------------


def rank(match: Match) -> int:
    """Read and judged by Claude first; counted words are a weaker sign than a score."""
    if match.fit_status == FitStatus.READY and match.fit_pct is not None:
        return match.fit_pct
    return round(match.keyword_score * 0.7)


@dataclass(frozen=True)
class MatchLists:
    new: list[Match]
    skipped: list[Match]
    filtered: list[Match]


async def list_matches(db: AsyncSession, user_id: uuid.UUID) -> MatchLists:
    search = await get_search(db, user_id)
    checked = search.succeeded_at if search else None
    alive = [
        m
        for m in await _user_matches(db, user_id)
        if checked is None or m.vacancy.last_seen_at >= checked - CLOSED_AFTER
    ]

    def by_status(status: MatchStatus) -> list[Match]:
        chosen = [m for m in alive if m.status == status]
        chosen.sort(key=lambda m: (rank(m), m.vacancy.posted_on or m.created_at.date()))
        return chosen[::-1][:MAX_LISTED]

    return MatchLists(
        by_status(MatchStatus.NEW),
        by_status(MatchStatus.SKIPPED),
        by_status(MatchStatus.FILTERED),
    )


async def applied_companies(db: AsyncSession, user_id: uuid.UUID) -> Counter[str]:
    """Applications per employer (normalized name), to warn about a second one."""
    apps = await list_applications(db, user_id)
    return Counter(normalize_company(a.company) for a in apps if a.applied_on is not None)


def times_applied(companies: Counter[str], match: Match) -> int:
    company = match.vacancy.company
    return companies[normalize_company(company)] if company else 0


async def get_match(db: AsyncSession, user_id: uuid.UUID, match_id: uuid.UUID) -> Match:
    match = await db.scalar(select(Match).where(Match.id == match_id, Match.user_id == user_id))
    if match is None:
        raise AccountError("vacancy_not_found")
    return match


async def skip(db: AsyncSession, user_id: uuid.UUID, match_id: uuid.UUID) -> Match:
    match = await get_match(db, user_id, match_id)
    if match.status == MatchStatus.TAKEN:
        raise AccountError("vacancy_already_taken")
    match.status = MatchStatus.SKIPPED
    await db.flush()
    return match


async def restore(db: AsyncSession, user_id: uuid.UUID, match_id: uuid.UUID) -> Match:
    match = await get_match(db, user_id, match_id)
    if match.status == MatchStatus.SKIPPED:
        match.status, match.reason = MatchStatus.NEW, None
        await db.flush()
    return match


_APPLICATION_JOB_TYPES = ("full_time", "part_time", "student", "minijob", "internship", "freelance")


async def take(
    db: AsyncSession, user_id: uuid.UUID, match_id: uuid.UUID, status: str
) -> Application:
    """Move the vacancy to the applications: `saved` for later or already `applied`."""
    match = await get_match(db, user_id, match_id)
    if match.status == MatchStatus.TAKEN and match.application_id is not None:
        raise AccountError("vacancy_already_taken")
    v = match.vacancy
    app = await create_application(
        db,
        user_id,
        kind=ApplicationKind.JOB,
        status=ApplicationStatus(status),
        company=v.company or "?",
        title=v.title[:200],
        url=v.url,
        location=v.location,
        source=SOURCE_LABELS.get(v.source, v.source),
        job_type=next((t for t in v.job_types if t in _APPLICATION_JOB_TYPES), None),
        pay_min=v.pay_min,
        pay_max=v.pay_max,
        pay_period=v.pay_period or "month",
        vacancy_text=v.text,
    )
    if match.fit_status == FitStatus.READY:
        app.fit_pct, app.fit_source, app.fit_status = match.fit_pct, "llm", FitStatus.READY
        app.fit_details = match.fit_details
    match.status, match.reason, match.application_id = MatchStatus.TAKEN, None, app.id
    await db.flush()
    return app


# --- which ones Claude reads ---------------------------------------------------------------


async def pick_for_scoring(db: AsyncSession, gate: LLMGate, user_id: uuid.UUID) -> list[uuid.UUID]:
    """Queue the best unread matches within today's share of the `score` cap.
    The caller commits and enqueues `score_match` for each id."""
    search = await get_search(db, user_id)
    user = await db.get(User, user_id)
    if search is None or user is None or not search.auto_score:
        return []
    status = await gate.status(db, user)
    if not status.available or status.paused_until is not None:
        return []
    usage = next(u for u in status.usage if u.kind == LLMKind.SCORE)
    waiting = await db.scalar(
        select(func.count())
        .select_from(Match)
        .where(
            Match.user_id == user_id, Match.fit_status.in_([FitStatus.QUEUED, FitStatus.SCORING])
        )
    )
    free = int(usage.cap * AUTO_SHARE) - usage.used - (waiting or 0)
    known = skill_names(_skills(await get_profile(db, user_id)))
    needed = MIN_AUTO_SKILLS if len(known) >= ENOUGH_SKILLS else 0
    best = [
        m
        for m in (await list_matches(db, user_id)).new
        if m.fit_status is None
        and m.keyword_score >= MIN_AUTO_SCORE
        and len(m.skills) >= needed
        and len(m.vacancy.text or "") >= MIN_SCORED_CHARS
    ]
    chosen = best[: max(free, 0)]
    for match in chosen:
        match.fit_status = FitStatus.QUEUED
    await db.flush()
    return [m.id for m in chosen]


async def request_match_score(db: AsyncSession, user_id: uuid.UUID, match_id: uuid.UUID) -> Match:
    match = await get_match(db, user_id, match_id)
    if len(match.vacancy.text or "") < MIN_SCORED_CHARS:
        raise AccountError("vacancy_text_too_short")
    if not _facts(await get_profile(db, user_id)):
        raise AccountError("no_profile")
    match.fit_status = FitStatus.QUEUED
    await db.flush()
    return match


async def export_search(db: AsyncSession, user_id: uuid.UUID) -> dict[str, Any] | None:
    search = await get_search(db, user_id)
    if search is None:
        return None
    return {
        "criteria": search.criteria,
        "enabled": search.enabled,
        "auto_score": search.auto_score,
        "vacancies": [
            {
                "title": m.vacancy.title,
                "company": m.vacancy.company,
                "url": m.vacancy.url,
                "status": m.status,
                "reason": m.reason,
                "skills": m.skills,
                "fit_pct": m.fit_pct,
                "fit_details": m.fit_details,
            }
            for m in await _user_matches(db, user_id)
        ],
    }
