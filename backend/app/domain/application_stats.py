"""Statistics over applications: pure functions, no database access.

"Applied" means the application was really sent; saved ones are not counted anywhere.
"""

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from statistics import mean, median

from app.db.models import Application
from app.db.models import ApplicationStatus as S
from app.domain.applications import PIPELINE

MIN_SAMPLE = 20  # below this, percentages say little; the UI warns about it
WEEKS = 8
MONTHS_PER_YEAR = 12
# Statuses that prove the other side reacted. A rejection is an answer, too.
RESPONSES = frozenset({S.REPLIED, S.INTERVIEW, S.OFFER, S.ACCEPTED, S.REJECTED})


@dataclass(frozen=True)
class Stage:
    status: str
    count: int
    rate: int | None  # % of the previous stage


@dataclass(frozen=True)
class PayGroup:
    currency: str
    basis: str  # month | hour | project
    average: int
    median: int
    count: int


@dataclass(frozen=True)
class Group:
    name: str | None
    applied: int
    replied: int
    interviews: int


@dataclass(frozen=True)
class Money:
    currency: str
    amount: Decimal


@dataclass(frozen=True)
class Stats:
    applied: int
    saved: int
    waiting: int
    rejected: int
    withdrawn: int
    enough_data: bool
    funnel: list[Stage]
    pay: list[PayGroup]
    pay_known: int
    fit_average: int | None
    fit_known: int
    response_rate: int | None
    response_days: int | None  # median days until the first answer
    by_source: list[Group]
    by_job_type: list[Group]
    by_cv_version: list[Group]
    weeks: list[tuple[date, int]]
    connects_spent: int
    connects_per_reply: int | None
    win_rate: int | None
    earned: list[Money] = field(default_factory=list)


def _pct(part: int, whole: int) -> int | None:
    return round(100 * part / whole) if whole else None


def reached(app: Application) -> int:
    """Index of the furthest funnel stage this application got to."""
    pipeline = PIPELINE[app.kind]
    seen = {e.status for e in app.events}
    if S.REJECTED in seen:
        seen.add(S.REPLIED)
    return max((i for i, stage in enumerate(pipeline) if stage in seen), default=0)


def _funnel(apps: list[Application], kind: str) -> list[Stage]:
    depth = [reached(a) for a in apps]
    stages: list[Stage] = []
    for i, status in enumerate(PIPELINE[kind]):
        count = sum(d >= i for d in depth)
        stages.append(Stage(status, count, _pct(count, stages[-1].count) if stages else None))
    return stages


def pay_value(app: Application) -> tuple[str, Decimal] | None:
    """(basis, amount): the middle of the range; yearly pay becomes monthly."""
    bounds = [p for p in (app.pay_min, app.pay_max) if p is not None]
    if not bounds:
        return None
    amount = Decimal(sum(bounds)) / len(bounds)
    if app.pay_period == "year":
        return "month", amount / MONTHS_PER_YEAR
    return app.pay_period, amount


def _pay(apps: list[Application]) -> list[PayGroup]:
    """Currencies and hourly/monthly/project pay are never mixed into one average."""
    groups: dict[tuple[str, str], list[Decimal]] = defaultdict(list)
    for app in apps:
        if (value := pay_value(app)) is not None:
            groups[app.currency, value[0]].append(value[1])
    result = [
        PayGroup(currency, basis, round(mean(v)), round(median(v)), len(v))
        for (currency, basis), v in groups.items()
    ]
    return sorted(result, key=lambda g: -g.count)


def _first_response(app: Application) -> date | None:
    return min((e.happened_on for e in app.events if e.status in RESPONSES), default=None)


def _groups(apps: Iterable[Application], key: Callable[[Application], str | None]) -> list[Group]:
    buckets: dict[str | None, list[Application]] = defaultdict(list)
    for app in apps:
        buckets[key(app)].append(app)
    result = []
    for name, items in buckets.items():
        pipeline = PIPELINE[items[0].kind]
        depth = [reached(a) for a in items]
        result.append(
            Group(
                name,
                len(items),
                sum(d >= pipeline.index(S.REPLIED) for d in depth),
                sum(d >= pipeline.index(S.INTERVIEW) for d in depth),
            )
        )
    return sorted(result, key=lambda g: (g.name is None, -g.applied, g.name or ""))


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def sent_this_week(apps: Iterable[Application], now: date) -> int:
    start = week_start(now)
    return sum(a.applied_on is not None and a.applied_on >= start for a in apps)


def _weeks(apps: list[Application], now: date) -> list[tuple[date, int]]:
    counts = Counter(week_start(a.applied_on) for a in apps if a.applied_on)
    first = week_start(now) - timedelta(weeks=WEEKS - 1)
    starts = [first + timedelta(weeks=i) for i in range(WEEKS)]
    return [(start, counts[start]) for start in starts]


def compute(all_apps: list[Application], kind: str, now: date) -> Stats:
    apps = [a for a in all_apps if a.applied_on is not None]
    funnel = _funnel(apps, kind)
    by_stage = {s.status: s.count for s in funnel}
    fits = [a.fit_pct for a in apps if a.fit_pct is not None]
    pay = _pay(apps)
    waits = [
        (answered - a.applied_on).days
        for a in apps
        if a.applied_on and (answered := _first_response(a)) is not None
    ]
    connects = sum(a.connects or 0 for a in apps)
    replied = by_stage[S.REPLIED]
    earned: dict[str, Decimal] = defaultdict(Decimal)
    for a in apps:
        if a.earned:
            earned[a.currency] += a.earned
    return Stats(
        applied=len(apps),
        saved=len(all_apps) - len(apps),
        waiting=sum(a.status in (S.APPLIED, S.VIEWED) for a in apps),
        rejected=sum(a.status == S.REJECTED for a in apps),
        withdrawn=sum(a.status == S.WITHDRAWN for a in apps),
        enough_data=len(apps) >= MIN_SAMPLE,
        funnel=funnel,
        pay=pay,
        pay_known=sum(g.count for g in pay),
        fit_average=round(mean(fits)) if fits else None,
        fit_known=len(fits),
        response_rate=_pct(replied, len(apps)),
        response_days=round(median(waits)) if waits else None,
        by_source=_groups(apps, lambda a: a.source),
        by_job_type=_groups(apps, lambda a: a.job_type),
        by_cv_version=_groups(apps, lambda a: a.cv_version),
        weeks=_weeks(apps, now),
        connects_spent=connects,
        connects_per_reply=round(connects / replied) if connects and replied else None,
        win_rate=_pct(by_stage[S.ACCEPTED], len(apps)),
        earned=[Money(c, amount) for c, amount in sorted(earned.items())],
    )
