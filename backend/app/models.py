"""Database models. After changing them, add a migration with `make db-revision m="what changed"`."""

from datetime import date, datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, TypeDecorator
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """Always returns times with a UTC offset. SQLite (tests) drops it otherwise."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


Json = JSON().with_variant(JSONB(), "postgresql")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(200), unique=True)
    role: Mapped[str] = mapped_column(String(30))


class ReferralPartner(Base):
    __tablename__ = "referral_partners"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    type: Mapped[str] = mapped_column(String(30))


class Enquiry(Base):
    """The form columns and narrative are what was submitted. Staff changes go in `confirmed`."""

    __tablename__ = "enquiries"

    id: Mapped[int] = mapped_column(primary_key=True)
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    source_channel: Mapped[str] = mapped_column(String(30))
    referral_partner_name: Mapped[str | None] = mapped_column(String(200))
    contact_name: Mapped[str | None] = mapped_column(String(200))
    contact_email: Mapped[str | None] = mapped_column(String(200))
    contact_phone: Mapped[str | None] = mapped_column(String(50))
    contact_role: Mapped[str | None] = mapped_column(String(30))
    exchange_type: Mapped[str | None] = mapped_column(String(30))
    property_location: Mapped[str | None] = mapped_column(String(200))
    estimated_value: Mapped[int | None]
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    expected_closing_date: Mapped[date | None]
    transaction_stage: Mapped[str | None] = mapped_column(String(30))
    narrative: Mapped[str] = mapped_column(Text)
    # new, analysed, analysis_failed or reviewed
    status: Mapped[str] = mapped_column(String(30), default="new")
    # {field: {"value", "by", "at"}}. Kept when the enquiry is analysed again.
    confirmed: Mapped[dict] = mapped_column(Json, default=dict)
    edited_draft: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[str | None] = mapped_column(String(100))
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    analyses: Mapped[list["EnquiryAnalysis"]] = relationship(
        order_by="EnquiryAnalysis.id", cascade="all, delete-orphan"
    )


class EnquiryAnalysis(Base):
    __tablename__ = "enquiry_analyses"

    id: Mapped[int] = mapped_column(primary_key=True)
    enquiry_id: Mapped[int] = mapped_column(ForeignKey("enquiries.id", ondelete="CASCADE"), index=True)
    model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str] = mapped_column(String(100))
    classification: Mapped[str] = mapped_column(String(40))
    confidence: Mapped[float]
    evidence_json: Mapped[list] = mapped_column(Json)
    facts_json: Mapped[dict] = mapped_column(Json)
    fact_evidence_json: Mapped[dict] = mapped_column(Json)
    gaps_json: Mapped[list] = mapped_column(Json)
    contradictions_json: Mapped[list] = mapped_column(Json)
    warnings_json: Mapped[list] = mapped_column(Json)
    actions_json: Mapped[list] = mapped_column(Json)
    email_draft: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class ExchangeCase(Base):
    __tablename__ = "exchange_cases"

    id: Mapped[int] = mapped_column(primary_key=True)
    exchange_type: Mapped[str] = mapped_column(String(30), default="unknown")
    case_owner: Mapped[str | None] = mapped_column(String(100))
    relinquished_transfer_date: Mapped[date | None]
    replacement_acquisition_date: Mapped[date | None]
    tax_return_due_date: Mapped[date | None]
    identification_status: Mapped[str] = mapped_column(String(30), default="unknown")
    identification_received_date: Mapped[date | None]
    replacement_property_status: Mapped[str] = mapped_column(String(30), default="unknown")
    open_tasks: Mapped[list] = mapped_column(Json, default=list)
    notes: Mapped[str] = mapped_column(Text, default="")
    last_updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    # The business day the exception rules last ran for this case.
    evaluated_on: Mapped[date | None]

    calculations: Mapped[list["DeadlineCalculation"]] = relationship(
        order_by="DeadlineCalculation.id", cascade="all, delete-orphan"
    )
    overrides: Mapped[list["DeadlineOverride"]] = relationship(
        order_by="DeadlineOverride.id", cascade="all, delete-orphan"
    )
    milestones: Mapped[list["CaseMilestone"]] = relationship(
        order_by="CaseMilestone.id", cascade="all, delete-orphan"
    )
    exceptions: Mapped[list["CaseException"]] = relationship(
        order_by="CaseException.id", cascade="all, delete-orphan", back_populates="case"
    )


class DeadlineCalculation(Base):
    """One row each time the inputs or the rule version change. Rows are never edited."""

    __tablename__ = "deadline_calculations"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("exchange_cases.id", ondelete="CASCADE"), index=True)
    inputs: Mapped[dict] = mapped_column(Json)
    identification_deadline: Mapped[date | None]
    completion_deadline: Mapped[date | None]
    shortened: Mapped[bool] = mapped_column(default=False)
    basis: Mapped[str] = mapped_column(Text)
    rule_version: Mapped[str] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class DeadlineOverride(Base):
    """The latest row per field is in force. A row with no override_value removes the override."""

    __tablename__ = "deadline_overrides"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("exchange_cases.id", ondelete="CASCADE"), index=True)
    field: Mapped[str] = mapped_column(String(30))  # identification or completion
    original_value: Mapped[date | None]
    override_value: Mapped[date | None]
    reason: Mapped[str] = mapped_column(Text)
    rule_version: Mapped[str] = mapped_column(String(50))
    user_name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class CaseMilestone(Base):
    __tablename__ = "case_milestones"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("exchange_cases.id", ondelete="CASCADE"), index=True)
    milestone_type: Mapped[str] = mapped_column(String(30))  # identification, completion or next_expected
    description: Mapped[str] = mapped_column(String(300))
    due_date: Mapped[date | None]
    status: Mapped[str] = mapped_column(String(30))
    confirmed_at: Mapped[date | None]


class CaseException(Base):
    __tablename__ = "exceptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("exchange_cases.id", ondelete="CASCADE"), index=True)
    rule_id: Mapped[str] = mapped_column(String(10))
    severity: Mapped[str] = mapped_column(String(30))
    problem_key: Mapped[str] = mapped_column(String(300))
    reason: Mapped[str] = mapped_column(Text)
    # open, acknowledged or resolved (by staff); cleared (by code, once the condition is no longer true)
    status: Mapped[str] = mapped_column(String(20), default="open")
    note: Mapped[str | None] = mapped_column(Text)
    handled_by: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    ai_explanation: Mapped[str | None] = mapped_column(Text)
    ai_action: Mapped[str | None] = mapped_column(Text)
    ai_prompt_version: Mapped[str | None] = mapped_column(String(100))
    ai_generated_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    case: Mapped[ExchangeCase] = relationship(back_populates="exceptions")


class AIRun(Base):
    __tablename__ = "ai_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    module: Mapped[str] = mapped_column(String(30))
    record_id: Mapped[int]
    provider: Mapped[str] = mapped_column(String(30))
    model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(30))  # ok, or an LLMError code
    attempts: Mapped[int] = mapped_column(default=1)
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    latency_ms: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    actor_name: Mapped[str] = mapped_column(String(100))
    entity: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[int | None]
    action: Mapped[str] = mapped_column(String(50))
    details: Mapped[dict] = mapped_column(Json, default=dict)
    timestamp: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class AppSetting(Base):
    """Threshold values changed in Demo admin. Anything not here uses config/rules.yaml."""

    __tablename__ = "app_settings"

    name: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[int]
