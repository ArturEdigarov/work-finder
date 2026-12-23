"""Fit score for one application: vacancy text vs. profile facts, through `LLMGate`."""

import json
import uuid
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Application, FitStatus, Profile, User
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


async def _set_status(
    session_factory: SessionFactory, application_id: uuid.UUID, status: FitStatus
) -> None:
    async with session_factory() as db:
        app = await db.get(Application, application_id)
        if app is not None and app.fit_status is not None:
            app.fit_status = status
            await db.commit()


async def run_fit_score(
    session_factory: SessionFactory, gate: LLMGate, application_id: uuid.UUID
) -> bool:
    """Called by the `score_application` task. Re-raises `LLMDeferred` / `LLMUnavailable`
    so the queue retries later."""
    async with session_factory() as db:
        app = await db.get(Application, application_id)
        if app is None or app.fit_status is None or not app.vacancy_text:
            return False  # deleted, or the user typed a number meanwhile
        user = await db.get_one(User, app.user_id)
        profile = await get_profile(db, app.user_id)
        facts = _facts_for_prompt(profile) if profile else []
        if not facts:
            app.fit_status = FitStatus.FAILED
            await db.commit()
            return False
        text = app.vacancy_text
        req = fit_score.PROMPT.build(
            user_id=app.user_id,
            language=LANGUAGE_NAMES.get(user.locale, "English"),
            facts=json.dumps(facts, ensure_ascii=False),
            title=json.dumps(app.title, ensure_ascii=False),
            vacancy=text[:MAX_VACANCY_CHARS],
        )
        app.fit_status = FitStatus.SCORING
        await db.commit()

    try:
        result = await gate.call(req)
    except (LLMDeferred, LLMUnavailable):
        await _set_status(session_factory, application_id, FitStatus.QUEUED)
        raise
    except LLMForbidden:
        await _set_status(session_factory, application_id, FitStatus.UNAVAILABLE)
        return False
    except LLMInvalidOutput:
        await _set_status(session_factory, application_id, FitStatus.FAILED)
        log.warning("fit_score_invalid_output", application_id=str(application_id))
        return False

    known = {f["id"] for f in facts}
    data = result.data
    async with session_factory() as db:
        app = await db.get(Application, application_id)
        if app is None or app.fit_status is None or app.vacancy_text != text:
            log.info("fit_score_stale", application_id=str(application_id))
            if app is not None and app.fit_status is not None:
                app.fit_status = None
                await db.commit()
            return False
        app.fit_pct = data.chance_pct
        app.fit_source = "llm"
        app.fit_status = FitStatus.READY
        app.fit_details = {
            "explanation": data.explanation,
            # A match without a real fact behind it is an invention: drop it.
            "matches": [m.requirement for m in data.matches if m.fact_id in known],
            "gaps": data.gaps,
            "missing_info": data.missing_info,
            "prompt_version": req.prompt_version,
        }
        await db.commit()
    log.info("fit_scored", application_id=str(application_id), prompt_version=req.prompt_version)
    return True
