"""Request bodies. Unknown fields and values outside the lists are rejected."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.enums import (
    Classification,
    ContactRole,
    ExchangeType,
    IdentificationStatus,
    ReplacementStatus,
    SourceChannel,
    Stage,
)

Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]
Day = Annotated[date, Field(ge=date(2000, 1, 1), le=date(2100, 1, 1))]
Money = Annotated[int, Field(ge=0, le=2_000_000_000)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def no_nul(cls, value):
        """PostgreSQL cannot store this character."""
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("contains an unreadable character")
        return value


class Login(Strict):
    email: Short
    password: str = Field(max_length=200)


class EnquiryIn(Strict):
    source_channel: SourceChannel
    narrative: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=5000)]
    referral_partner_name: Short | None = None
    contact_name: Short | None = None
    contact_email: Short | None = None
    contact_phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)] | None = None
    contact_role: ContactRole | None = None
    exchange_type: ExchangeType | None = None
    property_location: Short | None = None
    estimated_value: Money | None = None
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")] = "USD"
    expected_closing_date: Day | None = None
    transaction_stage: Stage | None = None


class EnquiryPatch(Strict):
    """Staff edits and confirmations. Sending the shown value unchanged confirms it."""

    classification: Classification | None = None
    property_location: Short | None = None
    estimated_value: Money | None = None
    expected_closing_date: Day | None = None
    transaction_stage: Stage | None = None
    closing_timing_text: Short | None = None
    relinquished_sale_status: Short | None = None
    improvement_scope: Short | None = None
    email_draft: Annotated[str, StringConstraints(max_length=5000)] | None = None
    reviewed: bool | None = None


class DateRulesIn(Strict):
    """Switches for the proposed, unapproved date rules."""

    reverse: bool | None = None
    improvement: bool | None = None


class Milestone(Strict):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    date: Day


class Task(Strict):
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    owner: Short | None = None
    due_date: Day | None = None
    status: Literal["open", "done"] = "open"


class CaseIn(Strict):
    exchange_type: ExchangeType = "unknown"
    case_owner: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    relinquished_transfer_date: Day | None = None
    replacement_acquisition_date: Day | None = None
    tax_return_due_date: Day | None = None
    identification_status: IdentificationStatus = "unknown"
    identification_received_date: Day | None = None
    replacement_property_status: ReplacementStatus = "unknown"
    next_expected_milestone: Milestone | None = None
    open_tasks: list[Task] = Field(default=[], max_length=20)
    notes: Annotated[str, StringConstraints(max_length=5000)] = ""


class CasePatch(CaseIn):
    """Only the fields that are sent are changed."""


class OverrideIn(Strict):
    field: Literal["identification", "completion"]
    # None removes the override and goes back to the calculated date.
    value: Day | None
    reason: Reason


class ExceptionPatch(Strict):
    status: Literal["open", "acknowledged", "resolved"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None
