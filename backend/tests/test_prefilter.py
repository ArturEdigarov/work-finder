from decimal import Decimal
from typing import Any

import pytest

from app.pipeline.prefilter import (
    Candidate,
    Criteria,
    contains_word,
    detect_language,
    evaluate,
    role_match,
    skill_names,
)

HANNOVER = (52.37, 9.74)
BERLIN = (52.52, 13.40)
GERMAN = "Wir suchen für die Küche einen Koch und bieten dir ein Team mit Herz. " * 4


def verdict(criteria: dict[str, Any] | None = None, **vacancy: Any) -> Any:
    c = Criteria(**({"roles": ["Koch"], "location": "Hannover"} | (criteria or {})))
    v = Candidate(**({"title": "Koch (m/w/d)", "points": [HANNOVER]} | vacancy))
    return evaluate(c, v, ["HACCP"], HANNOVER)


def test_unknown_fields_never_reject() -> None:
    strict = {"min_pay": 5000, "job_types": ["minijob"], "languages": ["en"], "radius_km": 1}
    assert verdict(strict, points=[]).reason is None


@pytest.mark.parametrize(
    ("criteria", "vacancy", "reason"),
    [
        ({"exclude": ["Senior"]}, {"title": "Senior Koch"}, "excluded_word"),
        ({"exclude": ["Chef"]}, {"title": "Küchenchef Koch"}, None),  # whole words only
        ({}, {"points": [BERLIN]}, "too_far"),
        ({}, {"points": [BERLIN, HANNOVER]}, None),  # one of the branches is near
        ({"remote": True}, {"points": [BERLIN], "home_office": True}, None),
        ({"remote": True}, {"points": [BERLIN], "home_office": None}, "too_far"),
        ({"job_types": ["full_time"]}, {"job_types": ["apprenticeship"]}, "job_type"),
        ({"min_pay": 3000}, {"pay_max": Decimal(30000), "pay_period": "year"}, "low_pay"),
        ({"min_pay": 3000}, {"pay_max": Decimal(20), "pay_period": "hour"}, None),
        ({"languages": ["en"]}, {"text": GERMAN}, "language"),
        ({"languages": ["de"]}, {"text": GERMAN}, None),
        ({}, {"title": "Lagerhelfer", "text": "Lager in Nachtschicht"}, "off_topic"),
        ({}, {"title": "Lagerhelfer"}, None),  # the text is not loaded yet
    ],
)
def test_reasons(criteria: dict[str, Any], vacancy: dict[str, Any], reason: str | None) -> None:
    assert verdict(criteria, **vacancy).reason == reason


def test_score_grows_with_role_and_skills() -> None:
    assert verdict().score == 50
    result = verdict(text="Kenntnisse in HACCP")
    assert (result.score, result.skills, result.distance_km) == (58, ["HACCP"], 0)


def test_words() -> None:
    assert not contains_word("JavaScript", "Java")
    assert contains_word("PHP, C++ und C#", "C++") and not contains_word("C++", "C")
    assert not contains_word("let us go", "Go")
    assert skill_names(["HTML/CSS", "React.js", "react"]) == ["HTML", "CSS", "React"]
    assert role_match(["Fullstack Entwickler"], Candidate("Full-Stack-Entwickler/in")) == 1
    assert detect_language("Koch gesucht") is None
