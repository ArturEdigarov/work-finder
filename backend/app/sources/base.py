"""Common shape of a vacancy source. One plugin per site; a broken plugin must say so
(`SourceError`) instead of quietly returning nothing."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Literal, Protocol

SourceErrorCode = Literal["source_unavailable", "source_changed", "location_unknown"]
Point = tuple[float, float]  # lat, lon


class SourceError(Exception):
    def __init__(self, code: SourceErrorCode, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


@dataclass(frozen=True)
class SourceQuery:
    what: str
    where: str | None  # None: the whole country
    radius_km: int = 50
    max_age_days: int = 28


@dataclass(frozen=True)
class RawVacancy:
    """Unknown fields stay None / empty — they are shown as "?", never guessed."""

    external_id: str
    url: str
    title: str
    company: str | None = None
    occupation: str | None = None
    location: str | None = None
    points: list[Point] = field(default_factory=list)
    home_office: bool | None = None
    job_types: list[str] = field(default_factory=list)
    pay_min: Decimal | None = None
    pay_max: Decimal | None = None
    pay_period: Literal["hour", "month", "year"] | None = None
    posted_on: date | None = None


@dataclass(frozen=True)
class SearchResult:
    vacancies: list[RawVacancy]
    center: Point | None  # coordinates of `SourceQuery.where`


class JobSource(Protocol):
    kind: str

    async def search(self, query: SourceQuery) -> SearchResult: ...

    async def description(self, external_id: str) -> str | None:
        """Full text; None when the vacancy is gone."""
        ...
