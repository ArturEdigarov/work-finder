"""Fit score: vacancy text vs. profile facts, through `LLMGate`.

The same rules for an application entered by hand and for a found vacancy (`Match`).
"""

import json
import uuid
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Application, FitStatus, Match, MatchStatus, Profile, User
from app.domain.accounts import AccountError
from app.domain.applications import get_application
from app.domain.profile import LANGUAGE_NAMES, SessionFactory, get_profile
from app.llm.gate import LLMDeferred, LLMForbidden, LLMGate
from app.llm.prompts import fit_score
from app.llm.provider import LLMInvalidOutput, LLMUnavailable

log = structlog.get_logger()

MIN_VACANCY_CHARS = 150  # a title alone is not worth an LLM call
MAX_VACANCY_CHARS = 15_000
# The model does not need to know who the applicant is.
PRIVATE_FACTS = frozenset({"personal"})


def _facts_for_prompt(profile: Profile) -> list[dict[str, Any]]:
    return [
        {"id": f["id"], "type": f["type"], "value": f["value"]}
        for f in profile.facts
        if f["type"] not in PRIVATE_FACTS
    ]


async def request_score(
    db: AsyncSession, user_id: uuid.UUID, application_id: uuid.UUID
) -> Application:
    """Cheap checks first; the caller commits and enqueues `score_application`."""
    app = await get_application(db, user_id, application_id)
    if len(app.vacancy_text or "") < MIN_VACANCY_CHARS:
        raise AccountError("vacancy_text_too_short")
    profile = await get_profile(db, user_id)
    if profile is None or not _facts_for_prompt(profile):
        raise AccountError("no_profile")
    app.fit_status = FitStatus.QUEUED
    await db.flush()
    return app


Scored = Application | Match


async def _load(db: AsyncSession, model: type[Scored], item_id: uuid.UUID) -> Scored | None:
    if model is Match:
        return await db.get(Match, item_id)
    return await db.get(Application, item_id)


async def _set_status(
    session_factory: SessionFactory,
    model: type[Scored],
    item_id: uuid.UUID,
    status: FitStatus,
) -> None:
    async with session_factory() as db:
        item = await _load(db, model, item_id)
        if item is not None and item.fit_status is not None:
            item.fit_status = status
            await db.commit()


def _vacancy(item: Scored) -> tuple[str, str | None]:
    if isinstance(item, Match):
        return item.vacancy.title, item.vacancy.text
    return item.title, item.vacancy_text


async def run_fit_score(
    session_factory: SessionFactory, gate: LLMGate, application_id: uuid.UUID
) -> bool:
    """Called by the `score_application` task."""
    return await _run(session_factory, gate, Application, application_id)


async def run_match_score(
    session_factory: SessionFactory, gate: LLMGate, match_id: uuid.UUID
) -> bool:
    """Called by the `score_match` task."""
    async with session_factory() as db:
        match = await db.get(Match, match_id)
        if match is not None and match.status != MatchStatus.NEW:
            match.fit_status = None  # skipped or taken while waiting: do not spend a call
            await db.commit()
            return False
    return await _run(session_factory, gate, Match, match_id)


async def _run(
    session_factory: SessionFactory,
    gate: LLMGate,
    model: type[Scored],
    item_id: uuid.UUID,
) -> bool:
    """Re-raises `LLMDeferred` / `LLMUnavailable` so the queue retries later."""
    async with session_factory() as db:
        item = await _load(db, model, item_id)
        if item is None or item.fit_status is None:
            return False  # deleted, or the user typed a number meanwhile
        title, text = _vacancy(item)
        if not text:
            return False
        user = await db.get_one(User, item.user_id)
        profile = await get_profile(db, item.user_id)
        facts = _facts_for_prompt(profile) if profile else []
        if not facts:
            item.fit_status = FitStatus.FAILED
            await db.commit()
            return False
        req = fit_score.PROMPT.build(
            user_id=item.user_id,
            language=LANGUAGE_NAMES.get(user.locale, "English"),
            facts=json.dumps(facts, ensure_ascii=False),
            title=json.dumps(title, ensure_ascii=False),
            vacancy=text[:MAX_VACANCY_CHARS],
        )
        item.fit_status = FitStatus.SCORING
        await db.commit()

    try:
        result = await gate.call(req)
    except (LLMDeferred, LLMUnavailable):
        await _set_status(session_factory, model, item_id, FitStatus.QUEUED)
        raise
    except LLMForbidden:
        await _set_status(session_factory, model, item_id, FitStatus.UNAVAILABLE)
        return False
    except LLMInvalidOutput:
        await _set_status(session_factory, model, item_id, FitStatus.FAILED)
        log.warning("fit_score_invalid_output", item_id=str(item_id))
        return False

    known = {f["id"] for f in facts}
    data = result.data
    async with session_factory() as db:
        item = await _load(db, model, item_id)
        if item is None or item.fit_status is None or _vacancy(item)[1] != text:
            log.info("fit_score_stale", item_id=str(item_id))
            if item is not None and item.fit_status is not None:
                item.fit_status = None
                await db.commit()
            return False
        item.fit_pct = data.chance_pct
        if isinstance(item, Application):
            item.fit_source = "llm"
        item.fit_status = FitStatus.READY
        item.fit_details = {
            "explanation": data.explanation,
            # A match without a real fact behind it is an invention: drop it.
            "matches": [m.requirement for m in data.matches if m.fact_id in known],
            "gaps": data.gaps,
            "missing_info": data.missing_info,
            "prompt_version": req.prompt_version,
        }
        await db.commit()
    log.info("fit_scored", item_id=str(item_id), prompt_version=req.prompt_version)
    return True
