"""Cheap selection without an LLM: does a vacancy pass the user's criteria, and how many of
the user's own words does it contain?

Pure functions, no I/O. Rule from PRODUCT §4.4: an unknown field never rejects a vacancy.
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal
from math import asin, cos, radians, sin, sqrt
from typing import Literal

from app.sources.base import Point

Reason = Literal["excluded_word", "too_far", "job_type", "low_pay", "language", "off_topic"]

ROLE_WEIGHT, SKILL_WEIGHT = 50, 50
FULL_SKILL_HITS = 6  # this many skills in one text is a very good sign
_MONTHS_PER_PERIOD = {"month": Decimal(1), "year": Decimal(1) / 12, "hour": Decimal("173.3")}


@dataclass(frozen=True)
class Criteria:
    roles: list[str]
    location: str | None = None
    radius_km: int = 50
    remote: bool = False
    exclude: list[str] = field(default_factory=list)
    job_types: list[str] = field(default_factory=list)  # empty: any
    languages: list[str] = field(default_factory=list)  # empty: any
    min_pay: int | None = None  # EUR gross per month, full-time


@dataclass(frozen=True)
class Candidate:
    title: str
    occupation: str | None = None
    text: str | None = None
    points: list[Point] = field(default_factory=list)
    home_office: bool | None = None
    job_types: list[str] = field(default_factory=list)
    pay_min: Decimal | None = None
    pay_max: Decimal | None = None
    pay_period: str | None = None


@dataclass(frozen=True)
class Verdict:
    reason: Reason | None  # None: passed
    score: int
    skills: list[str]
    distance_km: int | None


def distance_km(a: Point, b: Point) -> float:
    lat1, lon1, lat2, lon2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(h))


def contains_word(text: str, word: str) -> bool:
    """Whole words only: "Java" is not in "JavaScript". Very short names ("R", "Go", "C#")
    are compared with their case, otherwise they match ordinary words."""
    flags = 0 if len(word) <= 2 else re.IGNORECASE
    return re.search(rf"(?<![\w+#]){re.escape(word)}(?![\w+#])", text, flags) is not None


_DE = re.compile(r"\b(und|der|die|das|wir|mit|für|sie|ist|eine?n?|im|bei|dich|deine?)\b")
_EN = re.compile(r"\b(and|the|we|with|for|you|your|is|an?|our|of|to|are)\b")


def detect_language(text: str) -> str | None:
    """German or English by function words; None when the text is too short or mixed."""
    low = text.casefold()
    de, en = len(_DE.findall(low)), len(_EN.findall(low))
    if de + en < 10:
        return None
    if de >= 2 * en:
        return "de"
    return "en" if en >= 2 * de else None


def monthly_pay(amount: Decimal, period: str) -> Decimal | None:
    factor = _MONTHS_PER_PERIOD.get(period)
    return amount * factor if factor else None


def skill_names(raw: list[str]) -> list[str]:
    """ "HTML/CSS, React.js" as one entry → the names a vacancy would use."""
    names: list[str] = []
    for entry in raw:
        for part in re.split(r"[/,;()]|\s&\s", entry):
            name = re.sub(r"(?<=\w)\.js$", "", part.strip(), flags=re.IGNORECASE)
            if name and len(name) <= 40 and name.casefold() not in map(str.casefold, names):
                names.append(name)
    return names


def _compact(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.casefold())


def role_match(roles: list[str], candidate: Candidate) -> float:
    """Best share of a role's words found in the title. Joined spelling does not matter:
    "Full-Stack-Entwickler" contains "Fullstack Entwickler"."""
    title = _compact(f"{candidate.title} {candidate.occupation or ''}")
    best = 0.0
    for role in roles:
        words = [w for w in map(_compact, re.split(r"[\s/,()-]+", role)) if len(w) >= 2]
        if words:
            best = max(best, sum(w in title for w in words) / len(words))
    return best


def _nearest(points: list[Point], center: Point | None) -> int | None:
    if center is None or not points:
        return None
    return round(min(distance_km(center, p) for p in points))


def _reject(c: Criteria, v: Candidate, distance: int | None) -> Reason | None:
    if any(contains_word(v.title, word) for word in c.exclude):
        return "excluded_word"
    too_far = distance is not None and distance > c.radius_km
    if too_far and not (c.remote and v.home_office):
        return "too_far"
    if c.job_types and v.job_types and not set(c.job_types) & set(v.job_types):
        return "job_type"
    best_pay = v.pay_max or v.pay_min
    if c.min_pay and best_pay and v.pay_period:
        monthly = monthly_pay(best_pay, v.pay_period)
        if monthly is not None and monthly < c.min_pay:
            return "low_pay"
    if c.languages and v.text:
        language = detect_language(v.text)
        if language is not None and language not in c.languages:
            return "language"
    return None


def evaluate(c: Criteria, v: Candidate, skills: list[str], center: Point | None) -> Verdict:
    distance = _nearest(v.points, center)
    haystack = f"{v.title}\n{v.text or ''}"
    hits = [s for s in skills if contains_word(haystack, s)]
    role = role_match(c.roles, v)
    # A role may also be a skill ("React"): then the text decides, not the title.
    if role < 1 and any(contains_word(haystack, r) for r in c.roles):
        role = max(role, 0.5)
    score = round(
        ROLE_WEIGHT * role + SKILL_WEIGHT * min(len(hits), FULL_SKILL_HITS) / FULL_SKILL_HITS
    )
    reason = _reject(c, v, distance)
    # Site search is fuzzy. With the full text at hand, zero overlap means a wrong hit.
    if reason is None and v.text and score == 0:
        reason = "off_topic"
    return Verdict(reason, score, hits, distance)
