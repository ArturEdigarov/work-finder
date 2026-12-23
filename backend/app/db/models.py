import enum
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, Timestamps, UUIDPk
from app.db.types import EncryptedBytes, EncryptedJSON, EncryptedString


class Role(enum.StrEnum):
    OWNER = "owner"  # the only role allowed to use the Claude subscription provider
    USER = "user"
    ADMIN = "admin"


class User(UUIDPk, Timestamps, Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('owner', 'user', 'admin')", name="role_valid"),)

    email: Mapped[str] = mapped_column("email_enc", EncryptedString("users.email"))
    email_hash: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default=Role.USER)
    locale: Mapped[str] = mapped_column(String(8), default="ru")
    telegram_chat_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    weekly_goal: Mapped[int] = mapped_column(Integer, default=10, server_default="10")
    # Last day (Europe/Berlin) the "today" list was sent to Telegram.
    reminded_on: Mapped[date | None] = mapped_column(Date)

    consents: Mapped[list["Consent"]] = relationship(
        back_populates="user", passive_deletes=True, order_by="Consent.accepted_at"
    )


class AuthSession(UUIDPk, Base):
    """Server-side session: revocable, deleted together with the user."""

    __tablename__ = "sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped[User] = relationship(lazy="joined")


class Consent(UUIDPk, Base):
    __tablename__ = "consents"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[str] = mapped_column(String(32))
    accepted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="consents")


class TelegramLinkToken(Base):
    """One-time token for /start deep-link that binds a Telegram chat to an account."""

    __tablename__ = "telegram_link_tokens"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AuditLog(UUIDPk, Base):
    """Who did what and when. No personal data in `action`."""

    __tablename__ = "audit_log"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(64))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LlmUsage(UUIDPk, Base):
    """LLM calls that reached the model, per user, kind and day (Europe/Berlin) — daily caps."""

    __tablename__ = "llm_usage"
    __table_args__ = (
        UniqueConstraint("user_id", "kind", "day", name="uq_llm_usage_user_kind_day"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(16))
    day: Mapped[date] = mapped_column(Date)
    count: Mapped[int] = mapped_column(Integer, default=0)


class LlmState(Base):
    """Per-provider pause state. One row per provider name."""

    __tablename__ = "llm_state"

    provider: Mapped[str] = mapped_column(String(32), primary_key=True)
    paused_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set when the "limit, will continue later" message was sent for the current pause.
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Consecutive rate-limit hits without a successful call — drives the backoff.
    pause_streak: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class DocumentStatus(enum.StrEnum):
    EXTRACTED = "extracted"  # text is available
    NO_TEXT = "no_text"  # e.g. a scanned PDF — ask for DOCX / text PDF


class Document(UUIDPk, Base):
    """Uploaded file (Lebenslauf). File and extracted text are encrypted at rest."""

    __tablename__ = "documents"
    __table_args__ = (CheckConstraint("status IN ('extracted', 'no_text')", name="status_valid"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(16), default="cv")
    filename: Mapped[str] = mapped_column("filename_enc", EncryptedString("documents.filename"))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    file: Mapped[bytes] = mapped_column("file_enc", EncryptedBytes("documents.file"))
    text: Mapped[str | None] = mapped_column("text_enc", EncryptedString("documents.text"))
    status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProfileStatus(enum.StrEnum):
    QUEUED = "queued"  # waiting for the worker (or for an LLM pause to end)
    PARSING = "parsing"
    READY = "ready"
    FAILED = "failed"  # the model returned unusable output twice
    UNAVAILABLE = "unavailable"  # no LLM provider for this user (subscription is owner-only)


class Profile(UUIDPk, Timestamps, Base):
    """Structured profile = a list of facts. Letters and CV variants reference fact ids.

    `facts`: [{"id": "f_ab12cd34", "type": "experience", "value": {...},
               "source": "cv" | "user_answer" | "user_edit"}]
    Re-parsing replaces only `source == "cv"` facts.
    """

    __tablename__ = "profiles"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'parsing', 'ready', 'failed', 'unavailable')",
            name="status_valid",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    status: Mapped[str] = mapped_column(String(16))
    facts: Mapped[list[dict[str, object]]] = mapped_column(
        "facts_enc", EncryptedJSON("profiles.facts"), default=list
    )
    # Questions about gaps: [{"id": "q_…", "field", "question", "status": open|answered|
    # dismissed, "fact_ids": [...]}]. Column/AAD names are historical — keep them stable.
    questions: Mapped[list[dict[str, Any]] | None] = mapped_column(
        "suggested_questions_enc", EncryptedJSON("profiles.suggested_questions")
    )
    source_document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL")
    )
    prompt_version: Mapped[str | None] = mapped_column(String(32))
    version: Mapped[int] = mapped_column(Integer, default=0)
    parsed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ApplicationKind(enum.StrEnum):
    JOB = "job"
    FREELANCE = "freelance"


class ApplicationStatus(enum.StrEnum):
    SAVED = "saved"  # found, not applied yet
    APPLIED = "applied"
    VIEWED = "viewed"  # freelance only: the client opened the proposal
    REPLIED = "replied"
    INTERVIEW = "interview"  # freelance: a call
    OFFER = "offer"  # jobs only
    ACCEPTED = "accepted"  # job accepted / contract started
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class FitStatus(enum.StrEnum):
    QUEUED = "queued"
    SCORING = "scoring"
    READY = "ready"
    FAILED = "failed"
    UNAVAILABLE = "unavailable"


class Application(UUIDPk, Timestamps, Base):
    """One application the user sent (or plans to send), entered by hand or by the bot.

    Independent of a vacancy: most applications happen outside the service. Everything
    that identifies the employer or a person is encrypted, so search runs in memory.
    `status` is a cached copy of the latest `ApplicationEvent`.
    """

    __tablename__ = "applications"
    __table_args__ = (
        CheckConstraint("kind IN ('job', 'freelance')", name="kind_valid"),
        CheckConstraint(
            "status IN ('saved', 'applied', 'viewed', 'replied', 'interview', 'offer', "
            "'accepted', 'rejected', 'withdrawn')",
            name="status_valid",
        ),
        CheckConstraint("fit_pct BETWEEN 0 AND 100", name="fit_pct_range"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    company: Mapped[str] = mapped_column("company_enc", EncryptedString("applications.company"))
    title: Mapped[str] = mapped_column("title_enc", EncryptedString("applications.title"))
    url: Mapped[str | None] = mapped_column("url_enc", EncryptedString("applications.url"))
    contact: Mapped[str | None] = mapped_column(
        "contact_enc", EncryptedString("applications.contact")
    )
    notes: Mapped[str | None] = mapped_column("notes_enc", EncryptedString("applications.notes"))
    vacancy_text: Mapped[str | None] = mapped_column(
        "vacancy_text_enc", EncryptedString("applications.vacancy_text")
    )
    next_step: Mapped[str | None] = mapped_column(
        "next_step_enc", EncryptedString("applications.next_step")
    )
    next_step_on: Mapped[date | None] = mapped_column(Date)
    followed_up_on: Mapped[date | None] = mapped_column(Date)

    location: Mapped[str | None] = mapped_column(String(120))
    source: Mapped[str | None] = mapped_column(String(60))
    job_type: Mapped[str | None] = mapped_column(String(20))
    cv_version: Mapped[str | None] = mapped_column(String(60))
    applied_on: Mapped[date | None] = mapped_column(Date)
    # History before the last status change (statuses and dates only): one exact undo.
    undo: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))

    pay_min: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    pay_max: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    pay_period: Mapped[str] = mapped_column(String(8), default="month")

    fit_pct: Mapped[int | None] = mapped_column(Integer)
    fit_source: Mapped[str | None] = mapped_column(String(8))  # manual | llm
    fit_status: Mapped[str | None] = mapped_column(String(16))
    fit_details: Mapped[dict[str, Any] | None] = mapped_column(
        "fit_details_enc", EncryptedJSON("applications.fit_details")
    )

    # Freelance marketplaces only.
    connects: Mapped[int | None] = mapped_column(Integer)
    client_rating: Mapped[Decimal | None] = mapped_column(Numeric(2, 1))
    competitors: Mapped[int | None] = mapped_column(Integer)
    earned: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))

    events: Mapped[list["ApplicationEvent"]] = relationship(
        back_populates="application",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ApplicationEvent.created_at",
        lazy="selectin",
    )


class ApplicationEvent(UUIDPk, Base):
    """Status history. The funnel is computed from it, so a rejection after an interview
    still counts the interview."""

    __tablename__ = "application_events"

    application_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(16))
    happened_on: Mapped[date] = mapped_column(Date)
    # Set in Python: Postgres now() is constant within a transaction and would lose the order.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )

    application: Mapped[Application] = relationship(back_populates="events")


class SearchStatus(enum.StrEnum):
    IDLE = "idle"
    QUEUED = "queued"
    RUNNING = "running"
    FAILED = "failed"


class VacancySearch(UUIDPk, Timestamps, Base):
    """What the user looks for, and how the last search went. One per user."""

    __tablename__ = "vacancy_searches"
    __table_args__ = (
        CheckConstraint("status IN ('idle', 'queued', 'running', 'failed')", name="status_valid"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    # Fields of `pipeline.prefilter.Criteria`.
    criteria: Mapped[dict[str, Any]] = mapped_column(
        "criteria_enc", EncryptedJSON("vacancy_searches.criteria")
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    auto_score: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(16), default=SearchStatus.IDLE)
    error: Mapped[str | None] = mapped_column(String(32))
    attempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    succeeded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Vacancy(UUIDPk, Timestamps, Base):
    """Shared pool of public vacancies. Nothing personal, so nothing is encrypted."""

    __tablename__ = "vacancies"
    __table_args__ = (UniqueConstraint("source", "external_id"),)

    source: Mapped[str] = mapped_column(String(32))
    external_id: Mapped[str] = mapped_column(String(80))
    url: Mapped[str] = mapped_column(String(500))
    title: Mapped[str] = mapped_column(String(300))
    company: Mapped[str | None] = mapped_column(String(200))
    occupation: Mapped[str | None] = mapped_column(String(200))
    location: Mapped[str | None] = mapped_column(String(120))
    points: Mapped[list[list[float]]] = mapped_column(JSON, default=list)  # [[lat, lon], …]
    home_office: Mapped[bool | None] = mapped_column(Boolean)
    job_types: Mapped[list[str]] = mapped_column(JSON, default=list)
    pay_min: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    pay_max: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    pay_period: Mapped[str | None] = mapped_column(String(8))
    posted_on: Mapped[date | None] = mapped_column(Date)
    text: Mapped[str | None] = mapped_column(Text)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class MatchStatus(enum.StrEnum):
    NEW = "new"
    FILTERED = "filtered"  # did not pass the criteria, see `reason`
    SKIPPED = "skipped"
    TAKEN = "taken"  # moved to the applications


class Match(UUIDPk, Timestamps, Base):
    """One vacancy as seen by one user."""

    __tablename__ = "matches"
    __table_args__ = (
        UniqueConstraint("user_id", "vacancy_id"),
        CheckConstraint("status IN ('new', 'filtered', 'skipped', 'taken')", name="status_valid"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    vacancy_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vacancies.id", ondelete="CASCADE"), index=True
    )
    application_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("applications.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(16), default=MatchStatus.NEW)
    reason: Mapped[str | None] = mapped_column(String(16))
    keyword_score: Mapped[int] = mapped_column(Integer, default=0)
    distance_km: Mapped[int | None] = mapped_column(Integer)
    # Which of the user's skills the text mentions.
    skills: Mapped[list[str]] = mapped_column(
        "skills_enc", EncryptedJSON("matches.skills"), default=list
    )
    fit_pct: Mapped[int | None] = mapped_column(Integer)
    fit_status: Mapped[str | None] = mapped_column(String(16))
    fit_details: Mapped[dict[str, Any] | None] = mapped_column(
        "fit_details_enc", EncryptedJSON("matches.fit_details")
    )

    vacancy: Mapped[Vacancy] = relationship(lazy="joined", innerjoin=True)
