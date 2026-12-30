"""Loads the synthetic demo set. Dates are stored as offsets so warnings stay current."""

import json
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.db import Base
from app.models import (
    AIRun,
    AppSetting,
    AuditEvent,
    CaseMilestone,
    Enquiry,
    ExchangeCase,
    ReferralPartner,
    User,
)
from app.services import audit, refresh_all, today

SEED_FILE = Path(__file__).resolve().parents[2] / "data" / "demo" / "seed.json"
DEMO_USERS = [
    ("Ines Intake", "intake@example.com", "intake"),
    ("Omar Operations", "operations@example.com", "operations"),
    ("Mara Manager", "manager@example.com", "manager"),
    ("Ada Admin", "admin@example.com", "admin"),
]


def seed_data() -> dict:
    return json.loads(SEED_FILE.read_text())


def _day(base: date, offset: int | None) -> date | None:
    return base + timedelta(days=offset) if offset is not None else None


def _moment(day: date) -> datetime:
    """Noon UTC, but never later than now."""
    return min(datetime.combine(day, time(12), timezone.utc), datetime.now(timezone.utc))


def ensure_users(db: Session) -> None:
    known = set(db.scalars(select(User.email)))
    db.add_all(User(name=n, email=e, role=r) for n, e, r in DEMO_USERS if e not in known)
    db.commit()


def build_enquiry(row: dict, base: date) -> Enquiry:
    closing = _day(base, row.get("closing_offset"))
    narrative = row["text"]
    if closing:
        narrative = narrative.replace("{close}", f"{closing:%B} {closing.day}, {closing.year}")
    name = row["contact_name"]
    return Enquiry(
        received_at=_moment(base + timedelta(days=row["received_offset"])),
        source_channel=row["source_channel"],
        referral_partner_name=row.get("referral_partner_name"),
        contact_name=name,
        contact_email=f"{name.lower().replace('. ', '.').replace(' ', '.')}@example.com",
        contact_role=row["contact_role"],
        expected_closing_date=_day(base, row.get("form_closing_offset")),
        narrative=narrative,
        status="new",
        confirmed={},
    )


def build_case(row: dict, base: date) -> ExchangeCase:
    def day(name: str) -> date | None:
        fixed = row.get(f"{name}_date")
        return date.fromisoformat(fixed) if fixed else _day(base, row.get(f"{name}_offset"))

    transfer = day("transfer")
    tax_due = None
    if row.get("tax_due") and transfer:
        month = 10 if row["tax_due"] == "extended" else 4
        tax_due = date(transfer.year + 1, month, 15)
    case = ExchangeCase(
        exchange_type=row["exchange_type"],
        case_owner=row["case_owner"],
        relinquished_transfer_date=transfer,
        replacement_acquisition_date=day("acquisition"),
        tax_return_due_date=tax_due,
        identification_status=row["identification_status"],
        identification_received_date=day("received"),
        replacement_property_status=row["replacement_property_status"],
        notes=row["notes"],
        last_updated_at=_moment(base + timedelta(days=row["updated_offset"])),
    )
    step = row.get("next_milestone")
    if step:
        due = _day(base, step["offset"])
        case.milestones.append(
            CaseMilestone(
                milestone_type="next_expected", description=step["text"], due_date=due, status="open"
            )
        )
        case.open_tasks = [
            {
                "description": step["text"],
                "owner": row["case_owner"],
                "due_date": due.isoformat(),
                "status": "open",
            }
        ]
    return case


def reset_demo(db: Session, user: User | None = None) -> dict[str, int]:
    """Delete every record except the demo accounts, then load the synthetic set again."""
    if db.get_bind().dialect.name == "postgresql":
        # Also restarts the numbering, so the demo script can name records such as CASE-0004.
        names = ", ".join(t.name for t in Base.metadata.sorted_tables if t.name != "users")
        db.execute(text(f"TRUNCATE {names} RESTART IDENTITY"))
    for enquiry in db.scalars(select(Enquiry)):
        db.delete(enquiry)
    for case in db.scalars(select(ExchangeCase)):
        db.delete(case)
    db.flush()
    for table in (ReferralPartner, AIRun, AuditEvent, AppSetting):
        db.execute(delete(table))
    data, base = seed_data(), today()
    db.add_all(ReferralPartner(**p) for p in data["referral_partners"])
    db.add_all(build_enquiry(row, base) for row in data["enquiries"])
    db.add_all(build_case(row, base) for row in data["cases"])
    db.flush()
    refresh_all(db)
    audit(db, user, "demo", None, "demo_reset")
    db.commit()
    return {"enquiries": len(data["enquiries"]), "exchange_cases": len(data["cases"])}


def seed_if_empty(db: Session) -> None:
    ensure_users(db)
    if db.scalar(select(Enquiry.id).limit(1)) or db.scalar(select(ExchangeCase.id).limit(1)):
        return
    reset_demo(db)
