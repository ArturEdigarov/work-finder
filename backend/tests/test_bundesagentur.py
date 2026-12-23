from datetime import date
from typing import Any

import httpx
import pytest

from app.sources.base import SourceError, SourceQuery
from app.sources.bundesagentur import BundesagenturSource, parse_item

# Shortened real answer of the search endpoint (2026-12-23).
ITEM: dict[str, Any] = {
    "stellenangebotsart": "ARBEIT",
    "stellenangebotsTitel": "Koch (m/w/d)",
    "arbeitszeitVollzeit": True,
    "arbeitszeitTeilzeitFlexibel": True,
    "verguetungsangabe": "JAHRESGEHALT",
    "artDerVerguetung": "GEHALTSSPANNE",
    "gehaltsspanneVon": 36000.0,
    "gehaltsspanneBis": 42000.0,
    "stellenlokationen": [
        {"adresse": {"plz": "30539", "ort": "Hannover"}, "breite": 52.33, "laenge": 9.83},
        {"adresse": {"ort": "Celle"}, "breite": 52.62, "laenge": 10.08},
    ],
    "homeofficemoeglich": False,
    "datumErsteVeroeffentlichung": "2026-12-16",
    "hauptberuf": "Koch/Köchin",
    "firma": "Muster GmbH",
    "referenznummer": "13884-345957-S",
}
PLACE = {"suchmodus": "UMKREISSUCHE", "koordinaten": [{"lat": 52.39, "lon": 9.75}]}


def source(*answers: httpx.Response) -> tuple[BundesagenturSource, list[httpx.Request]]:
    queue, requests = list(answers), []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return queue.pop(0)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return BundesagenturSource(client, pause=0), requests


def page(items: list[dict[str, Any]], total: int | None = None) -> httpx.Response:
    data = {"maxErgebnisse": len(items) if total is None else total, "woOutput": PLACE}
    return httpx.Response(200, json=data | ({"ergebnisliste": items} if items else {}))


def test_parse_known_and_unknown_fields() -> None:
    v = parse_item(ITEM)
    assert v is not None
    assert (v.location, v.job_types) == ("Hannover +1", ["full_time", "part_time"])
    assert (v.pay_min, v.pay_max, v.pay_period) == (36000, 42000, "year")
    assert v.posted_on == date(2026, 12, 16)
    assert v.url.endswith("/13884-345957-S")

    bare = parse_item({"referenznummer": "1", "stellenangebotsTitel": "Werkstudent IT"})
    assert bare is not None
    assert (bare.company, bare.pay_max, bare.home_office, bare.points) == (None, None, None, [])
    assert bare.job_types == ["student"]


async def test_search_pages_and_center() -> None:
    many = [ITEM | {"referenznummer": str(i)} for i in range(100)]
    src, requests = source(page(many, 101), page([ITEM], 101))
    result = await src.search(SourceQuery("Koch", "Hannover", 30))
    assert len(result.vacancies) == 101 and result.center == (52.39, 9.75)
    assert requests[0].url.params["umkreis"] == "30" and requests[1].url.params["page"] == "2"


async def test_nothing_found_is_not_an_error() -> None:
    src, _ = source(page([]))
    assert (await src.search(SourceQuery("Koch", "Hannover"))).vacancies == []


@pytest.mark.parametrize(
    ("answers", "code"),
    [
        ([httpx.Response(403)], "source_changed"),
        ([httpx.Response(200, text="<html>")], "source_changed"),
        ([httpx.Response(200, json={"stellen": []})], "source_changed"),
        ([page([{"neu": 1}])], "source_changed"),
        ([httpx.Response(503)] * 3, "source_unavailable"),
        (
            [
                httpx.Response(
                    200, json={"maxErgebnisse": 0, "woOutput": {"suchmodus": "UNGUELTIG"}}
                )
            ],
            "location_unknown",
        ),
    ],
)
async def test_problems_are_reported(answers: list[httpx.Response], code: str) -> None:
    src, _ = source(*answers)
    with pytest.raises(SourceError) as error:
        await src.search(SourceQuery("Koch", "Hannover"))
    assert error.value.code == code


async def test_description_retries_and_gone() -> None:
    text = {"stellenangebotsBeschreibung": "\n\n\nA\n \n\nB"}
    src, _ = source(httpx.Response(500), httpx.Response(200, json=text), httpx.Response(404))
    assert await src.description("1-2-S") == "A\n\nB"
    assert await src.description("1-2-S") is None
