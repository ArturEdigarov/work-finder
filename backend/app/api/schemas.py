import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, EmailStr, Field, StringConstraints

Locale = Literal["de", "en", "ru", "uk"]


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    consent_version: str
    locale: Locale = "ru"


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    locale: str
    telegram_linked: bool
    created_at: datetime


class UpdateMeIn(BaseModel):
    locale: Locale


class TelegramLinkOut(BaseModel):
    url: str
    expires_in_minutes: int


class DeleteMeIn(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class ConsentInfoOut(BaseModel):
    version: str


class ErrorOut(BaseModel):
    detail: str


class LlmKindUsageOut(BaseModel):
    kind: Literal["parse", "score", "draft", "check"]
    used: int
    cap: int


class LlmStatusOut(BaseModel):
    provider: str
    available: bool
    paused_until: datetime | None
    day: date
    usage: list[LlmKindUsageOut]


class DocumentOut(BaseModel):
    id: uuid.UUID
    filename: str
    content_type: str
    size_bytes: int
    status: Literal["extracted", "no_text"]
    text_chars: int
    created_at: datetime


class FactOut(BaseModel):
    id: str
    type: str
    value: dict[str, object]
    source: Literal["cv", "user_answer", "user_edit"]


class QuestionOut(BaseModel):
    id: str
    field: str
    question: str
    status: Literal["open", "answered", "dismissed"]


class ProfileOut(BaseModel):
    status: Literal["queued", "parsing", "ready", "failed", "unavailable"]
    version: int
    parsed_at: datetime | None
    prompt_version: str | None
    facts: list[FactOut]
    questions: list[QuestionOut]


FactType = Literal[
    "personal", "location", "profession", "desired_role", "experience", "education",
    "skill", "language", "certificate", "driving_license", "other", "answer",
]  # fmt: skip
FactValue = dict[str, str | list[str] | None]


class AnswerIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class FactIn(BaseModel):
    type: FactType
    value: FactValue


class FactUpdateIn(BaseModel):
    value: FactValue


# --- applications -------------------------------------------------------------------------

Kind = Literal["job", "freelance"]
AppStatus = Literal[
    "saved", "applied", "viewed", "replied", "interview", "offer", "accepted", "rejected",
    "withdrawn",
]  # fmt: skip
JobType = Literal["full_time", "part_time", "student", "minijob", "internship", "freelance"]
PayPeriod = Literal["hour", "month", "year", "project"]
Currency = Annotated[str, StringConstraints(pattern="^[A-Z]{3}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
MAX_MONEY = 9_999_999


class ApplicationFields(BaseModel):
    """Optional details, shared by create and update."""

    location: str | None = Field(None, max_length=120)
    url: str | None = Field(None, max_length=2000)
    source: str | None = Field(None, max_length=60)
    job_type: JobType | None = None
    cv_version: str | None = Field(None, max_length=60)
    contact: str | None = Field(None, max_length=300)
    notes: str | None = Field(None, max_length=10_000)
    vacancy_text: str | None = Field(None, max_length=30_000)
    next_step: str | None = Field(None, max_length=200)
    next_step_on: date | None = None
    applied_on: date | None = None
    pay_min: Decimal | None = Field(None, ge=0, le=MAX_MONEY)
    pay_max: Decimal | None = Field(None, ge=0, le=MAX_MONEY)
    fit_pct: int | None = Field(None, ge=0, le=100)
    connects: int | None = Field(None, ge=0, le=1000)
    client_rating: Decimal | None = Field(None, ge=0, le=5)
    competitors: int | None = Field(None, ge=0, le=10_000)
    earned: Decimal | None = Field(None, ge=0, le=MAX_MONEY)


class ApplicationIn(ApplicationFields):
    kind: Kind = "job"
    company: Name
    title: Name
    currency: Currency = "EUR"
    pay_period: PayPeriod = "month"
    status: AppStatus = "applied"
    status_on: date | None = None


class ApplicationUpdateIn(ApplicationFields):
    """Only the fields that are sent change."""

    company: Name | None = None
    title: Name | None = None
    currency: Currency | None = None
    pay_period: PayPeriod | None = None

    def changes(self) -> dict[str, Any]:
        """Sent fields; null clears a detail but is ignored where a value is required."""
        required = {"company", "title", "currency", "pay_period"}
        sent = self.model_dump(exclude_unset=True)
        return {k: v for k, v in sent.items() if v is not None or k not in required}


class StatusIn(BaseModel):
    status: AppStatus
    on: date | None = None


class CompanyIn(BaseModel):
    company: str = Field(max_length=200)


class GoalIn(BaseModel):
    weekly_goal: int = Field(ge=1, le=100)


class TodoOut(BaseModel):
    kind: Literal["decide", "prepare", "answer", "step", "follow_up", "stale"]
    days: int | None


class ApplicationEventOut(BaseModel):
    status: AppStatus
    happened_on: date


class FitDetailsOut(BaseModel):
    explanation: str
    matches: list[str]
    gaps: list[str]
    missing_info: list[str]


class ApplicationOut(BaseModel):
    id: uuid.UUID
    kind: Kind
    status: AppStatus
    company: str
    title: str
    location: str | None
    url: str | None
    source: str | None
    job_type: JobType | None
    cv_version: str | None
    applied_on: date | None
    pay_min: float | None
    pay_max: float | None
    currency: str
    pay_period: PayPeriod
    fit_pct: int | None
    fit_source: Literal["manual", "llm"] | None
    fit_status: Literal["queued", "scoring", "ready", "failed", "unavailable"] | None
    next_step: str | None
    next_step_on: date | None
    todo: TodoOut | None
    can_undo: bool
    connects: int | None
    client_rating: float | None
    competitors: int | None
    earned: float | None


class ApplicationDetailOut(ApplicationOut):
    contact: str | None
    notes: str | None
    vacancy_text: str | None
    fit_details: FitDetailsOut | None
    events: list[ApplicationEventOut]


class StageOut(BaseModel):
    status: AppStatus
    count: int
    rate: int | None


class PayGroupOut(BaseModel):
    currency: str
    basis: Literal["month", "hour", "project"]
    average: int
    median: int
    count: int


class GroupOut(BaseModel):
    name: str | None
    applied: int
    replied: int
    interviews: int


class WeekOut(BaseModel):
    start: date
    count: int


class MoneyOut(BaseModel):
    currency: str
    amount: float


class ApplicationStatsOut(BaseModel):
    kind: Kind
    applied: int
    saved: int
    waiting: int
    rejected: int
    withdrawn: int
    enough_data: bool
    funnel: list[StageOut]
    pay: list[PayGroupOut]
    pay_known: int
    fit_average: int | None
    fit_known: int
    response_rate: int | None
    response_days: int | None
    by_source: list[GroupOut]
    by_job_type: list[GroupOut]
    by_cv_version: list[GroupOut]
    weeks: list[WeekOut]
    weekly_goal: int
    sent_this_week: int  # jobs and freelance together
    connects_spent: int
    connects_per_reply: int | None
    win_rate: int | None
    earned: list[MoneyOut]


# --- vacancies ----------------------------------------------------------------------------

Word = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
VacancyJobType = Literal[
    "full_time", "part_time", "student", "minijob", "internship", "apprenticeship", "freelance"
]
FitStatusName = Literal["queued", "scoring", "ready", "failed", "unavailable"]


class CriteriaModel(BaseModel):
    """Fields of `pipeline.prefilter.Criteria`."""

    roles: list[Word] = Field(max_length=8)
    location: str | None = Field(None, max_length=80)
    radius_km: int = Field(50, ge=0, le=200)
    remote: bool = False
    exclude: list[Word] = Field(default_factory=list, max_length=20)
    job_types: list[VacancyJobType] = Field(default_factory=list)
    languages: list[Literal["de", "en"]] = Field(default_factory=list)
    min_pay: int | None = Field(None, ge=1, le=100_000)


class SearchIn(BaseModel):
    criteria: CriteriaModel
    enabled: bool = True
    auto_score: bool = True


class SearchOut(BaseModel):
    saved: bool  # False: `criteria` is a suggestion from the profile
    criteria: CriteriaModel
    enabled: bool
    auto_score: bool
    status: Literal["idle", "queued", "running", "failed"]
    error: str | None
    succeeded_at: datetime | None


class VacancyOut(BaseModel):
    id: uuid.UUID
    status: Literal["new", "filtered", "skipped", "taken"]
    reason: str | None
    title: str
    company: str | None
    location: str | None
    distance_km: int | None
    home_office: bool | None
    job_types: list[VacancyJobType]
    pay_min: float | None
    pay_max: float | None
    pay_period: PayPeriod | None
    posted_on: date | None
    url: str
    source: str
    skills: list[str]
    fit_pct: int | None
    fit_status: FitStatusName | None
    can_score: bool
    applied_before: int  # earlier applications to this company


class VacancyDetailOut(VacancyOut):
    text: str | None
    fit_details: FitDetailsOut | None


class VacancyListsOut(BaseModel):
    new: list[VacancyOut]
    skipped: list[VacancyOut]
    filtered: list[VacancyOut]


class TakeIn(BaseModel):
    status: Literal["saved", "applied"]


class TakenOut(BaseModel):
    application_id: uuid.UUID
