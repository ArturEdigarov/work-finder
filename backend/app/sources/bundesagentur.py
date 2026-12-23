"""Bundesagentur für Arbeit (the database behind the Jobcenter), public JSON endpoints.

No login. The API is unofficial: it is what the agency's own website calls, with the public
key of that website. Requests are sequential with a pause between them.
"""

import asyncio
import base64
import re
from datetime import date
from decimal import Decimal
from typing import Any, Literal
from urllib.parse import quote

import httpx

from app.sources.base import Point, RawVacancy, SearchResult, SourceError, SourceQuery

BASE_URL = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service"
PUBLIC_WEBSITE_KEY = "jobboerse-jobsuche"  # not a secret: sent by every visitor's browser
VACANCY_URL = "https://www.arbeitsagentur.de/jobsuche/jobdetail/"
PAGE_SIZE = 100
MAX_PAGES = 3
PAUSE_SECONDS = 0.7
ATTEMPTS = 3

_TYPE_BY_OFFER = {
    "AUSBILDUNG": "apprenticeship",
    "PRAKTIKUM_TRAINEE": "internship",
    "SELBSTAENDIGKEIT": "freelance",
}
_PART_TIME = (
    "arbeitszeitTeilzeitVormittag",
    "arbeitszeitTeilzeitNachmittag",
    "arbeitszeitTeilzeitAbend",
    "arbeitszeitTeilzeitFlexibel",
)
_PERIODS: dict[str, Literal["hour", "month", "year"]] = {
    "STUNDENLOHN": "hour",
    "MONATSGEHALT": "month",
    "JAHRESGEHALT": "year",
}


def _money(value: Any) -> Decimal | None:
    return Decimal(str(value)) if isinstance(value, int | float) and value > 0 else None


def _job_types(item: dict[str, Any], title: str) -> list[str]:
    if special := _TYPE_BY_OFFER.get(item.get("stellenangebotsart", "")):
        return [special]
    if re.search(r"werkstudent|working student", title, re.IGNORECASE):
        return ["student"]
    types = []
    if item.get("arbeitszeitVollzeit"):
        types.append("full_time")
    if any(item.get(flag) for flag in _PART_TIME):
        types.append("part_time")
    if item.get("istGeringfuegigeBeschaeftigung"):
        types.append("minijob")
    return types


def _places(item: dict[str, Any]) -> tuple[str | None, list[Point]]:
    cities: list[str] = []
    points: list[Point] = []
    for place in item.get("stellenlokationen") or []:
        city = (place.get("adresse") or {}).get("ort")
        if city and city not in cities:
            cities.append(city)
        lat, lon = place.get("breite"), place.get("laenge")
        if isinstance(lat, int | float) and isinstance(lon, int | float):
            points.append((lat, lon))
    if not cities:
        return None, points
    more = f" +{len(cities) - 1}" if len(cities) > 1 else ""
    return cities[0][:100] + more, points


def _posted(item: dict[str, Any]) -> date | None:
    try:
        return date.fromisoformat(str(item.get("datumErsteVeroeffentlichung"))[:10])
    except ValueError:
        return None


def parse_item(item: dict[str, Any]) -> RawVacancy | None:
    external_id, title = item.get("referenznummer"), item.get("stellenangebotsTitel")
    if not external_id or not title:
        return None
    location, points = _places(item)
    period = _PERIODS.get(item.get("verguetungsangabe") or "")
    fixed = _money(item.get("festgehalt"))
    low = _money(item.get("gehaltsspanneVon")) or fixed
    high = _money(item.get("gehaltsspanneBis")) or fixed
    return RawVacancy(
        external_id=str(external_id)[:80],
        url=VACANCY_URL + quote(str(external_id), safe=""),
        title=str(title).strip()[:300],
        company=(item.get("firma") or "").strip()[:200] or None,
        occupation=(item.get("hauptberuf") or "")[:200] or None,
        location=location,
        points=points,
        home_office=item.get("homeofficemoeglich"),
        job_types=_job_types(item, str(title)),
        pay_min=low if period else None,
        pay_max=high if period else None,
        pay_period=period if low or high else None,
        posted_on=_posted(item),
    )


class BundesagenturSource:
    kind = "arbeitsagentur"

    def __init__(self, client: httpx.AsyncClient, pause: float = PAUSE_SECONDS) -> None:
        self._client = client
        self._pause = pause

    async def _get(self, path: str, params: dict[str, str | int] | None = None) -> Any:
        """JSON, or None for 404. Transient errors are retried with growing pauses."""
        problem = ""
        for attempt in range(ATTEMPTS):
            await asyncio.sleep(self._pause * 4**attempt)
            try:
                resp = await self._client.get(
                    BASE_URL + path, params=params, headers={"X-API-Key": PUBLIC_WEBSITE_KEY}
                )
            except httpx.TransportError as exc:
                problem = type(exc).__name__
                continue
            if resp.status_code == 404:
                return None
            if resp.status_code == 429 or resp.status_code >= 500:
                problem = f"HTTP {resp.status_code}"
                continue
            if resp.status_code != 200:
                raise SourceError("source_changed", f"HTTP {resp.status_code}")
            try:
                return resp.json()
            except ValueError as exc:
                raise SourceError("source_changed", "not JSON") from exc
        raise SourceError("source_unavailable", problem)

    async def search(self, query: SourceQuery) -> SearchResult:
        params: dict[str, str | int] = {
            "was": query.what,
            "size": PAGE_SIZE,
            "veroeffentlichtseit": query.max_age_days,
        }
        if query.where:
            params |= {"wo": query.where, "umkreis": query.radius_km}
        found: list[RawVacancy] = []
        center: Point | None = None
        for page in range(1, MAX_PAGES + 1):
            data = await self._get("/pc/v6/jobs", params | {"page": page})
            if not isinstance(data, dict) or "maxErgebnisse" not in data:
                raise SourceError("source_changed", "no result count")
            place = data.get("woOutput") or {}
            if place.get("suchmodus") == "UNGUELTIG":
                raise SourceError("location_unknown")
            if coordinates := place.get("koordinaten"):
                center = (coordinates[0]["lat"], coordinates[0]["lon"])
            items = data.get("ergebnisliste") or []
            parsed = [v for item in items if (v := parse_item(item)) is not None]
            if (items and not parsed) or (page == 1 and data["maxErgebnisse"] and not items):
                raise SourceError("source_changed", "unreadable results")
            found += parsed
            if len(items) < PAGE_SIZE:
                break
        return SearchResult(found, center)

    async def description(self, external_id: str) -> str | None:
        encoded = quote(base64.b64encode(external_id.encode()).decode(), safe="")
        data = await self._get(f"/pc/v4/jobdetails/{encoded}")
        if data is None:
            return None
        text = str(data.get("stellenangebotsBeschreibung") or "")
        return re.sub(r"\n\s*\n+", "\n\n", text).strip()
