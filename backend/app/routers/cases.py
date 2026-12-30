from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, UploadFile
from sqlalchemy import select

from app import csv_import
from app.auth import CurrentUser, Db
from app.exception_rules import SEVERITY_ORDER
from app.llm import LLMError
from app.models import AuditEvent, CaseException, CaseMilestone, DeadlineOverride, ExchangeCase, now
from app.rules_config import rules
from app.schemas import CaseIn, CasePatch, ExceptionPatch, OverrideIn
from app.services import (
    ACTIVE,
    active_override,
    audit,
    clear_explanations,
    deadlines_in_force,
    explain_case,
    is_outdated,
    iso,
    latest_override,
    refresh_all,
    refresh_case,
    today,
)

router = APIRouter(prefix="/api", tags=["exchange cases"])
MAX_OVERRIDE_DAYS = 730


def uses_proposed_rule(case: ExchangeCase) -> bool:
    """True if a date comes from a rule that the client has not approved for this exchange type."""
    calc = case.calculations[-1]
    return (
        case.exchange_type != "deferred"
        and calc.identification_deadline is not None
        and (calc.rule_version.endswith("-proposed"))
    )


def ref(case: ExchangeCase) -> str:
    return f"CASE-{case.id:04d}"


def exception_view(x: CaseException) -> dict:
    rule = rules()["exception_rules"][x.rule_id]
    return {
        "id": x.id,
        "case_id": x.case_id,
        "case_ref": ref(x.case),
        "case_owner": x.case.case_owner,
        "rule_id": x.rule_id,
        "title": rule["title"],
        "severity": x.severity,
        "reason": x.reason,
        "standard_action": rule["action"],
        "status": x.status,
        "note": x.note,
        "handled_by": x.handled_by,
        "created_at": iso(x.created_at),
        "resolved_at": iso(x.resolved_at),
        "ai_explanation": x.ai_explanation,
        "ai_action": x.ai_action,
        "ai_generated_at": iso(x.ai_generated_at),
        "ai_prompt_version": x.ai_prompt_version,
    }


def by_severity(x: CaseException) -> tuple:
    return SEVERITY_ORDER.index(x.severity), x.id


def summary(case: ExchangeCase) -> dict:
    identification, completion = deadlines_in_force(case)
    active = sorted((x for x in case.exceptions if x.status in ACTIVE), key=by_severity)
    return {
        "id": case.id,
        "ref": ref(case),
        "exchange_type": case.exchange_type,
        "case_owner": case.case_owner,
        "identification_deadline": identification,
        "completion_deadline": completion,
        "proposed_rule": uses_proposed_rule(case),
        "manual_review_required": identification is None or completion is None,
        "overridden": any(active_override(case, f) for f in ("identification", "completion")),
        "identification_status": case.identification_status,
        "replacement_property_status": case.replacement_property_status,
        "top_severity": active[0].severity if active else None,
        "active_exceptions": len(active),
        "last_updated_at": iso(case.last_updated_at),
    }


def detail(db: Db, case: ExchangeCase) -> dict:
    calc = case.calculations[-1]
    calculated = {"identification": calc.identification_deadline, "completion": calc.completion_deadline}
    deadlines = {}
    for field, value in calculated.items():
        o = latest_override(case, field)
        outdated = o is not None and is_outdated(case, o)
        deadlines[field] = {
            "calculated": value,
            "in_force": o.override_value if o and not outdated else value,
            "override": {
                "value": o.override_value,
                "original": o.original_value,
                "reason": o.reason,
                "by": o.user_name,
                "at": iso(o.created_at),
                # The case dates changed after the override, so it is not in force any more.
                "outdated": outdated,
            }
            if o
            else None,
        }
    step = next((m for m in case.milestones if m.milestone_type == "next_expected"), None)
    exception_ids = [x.id for x in case.exceptions]
    events = db.scalars(
        select(AuditEvent)
        .where(
            ((AuditEvent.entity == "exchange_case") & (AuditEvent.entity_id == case.id))
            | ((AuditEvent.entity == "exception") & AuditEvent.entity_id.in_(exception_ids))
        )
        .order_by(AuditEvent.id.desc())
    )
    return {
        **summary(case),
        "relinquished_transfer_date": case.relinquished_transfer_date,
        "replacement_acquisition_date": case.replacement_acquisition_date,
        "tax_return_due_date": case.tax_return_due_date,
        "identification_received_date": case.identification_received_date,
        "next_expected_milestone": {"text": step.description, "date": step.due_date} if step else None,
        "open_tasks": case.open_tasks,
        "notes": case.notes,
        "calculation": {
            "basis": calc.basis,
            "rule_version": calc.rule_version,
            "shortened": calc.shortened,
            "check_tax_year": unusual_tax_year(case),
            "inputs": calc.inputs,
            "created_at": iso(calc.created_at),
            "count": len(case.calculations),
        },
        "deadlines": deadlines,
        "override_history": [
            {
                "field": o.field,
                "original": o.original_value,
                "value": o.override_value,
                "reason": o.reason,
                "by": o.user_name,
                "at": iso(o.created_at),
            }
            for o in reversed(case.overrides)
        ],
        "milestones": [
            {
                "type": m.milestone_type,
                "description": m.description,
                "due_date": m.due_date,
                "status": m.status,
                "confirmed_at": m.confirmed_at,
            }
            for m in case.milestones
        ],
        "exceptions": [
            exception_view(x)
            for x in sorted(case.exceptions, key=lambda x: (x.status not in ACTIVE, *by_severity(x)))
        ],
        "history": [
            {"at": iso(v.timestamp), "by": v.actor_name, "action": v.action, "details": v.details}
            for v in events
        ],
    }


def unusual_tax_year(case: ExchangeCase) -> bool:
    """The return for the transfer year is normally due the year after. Other years need a second look."""
    transfer, tax = case.relinquished_transfer_date, case.tax_return_due_date
    return bool(transfer and tax and tax.year != transfer.year + 1)


def get_or_404(db: Db, case_id: int, lock: bool = False) -> ExchangeCase:
    case = db.get(ExchangeCase, case_id, with_for_update=lock)
    if case is None:
        raise HTTPException(404, "Exchange case not found.")
    return case


def _apply(case: ExchangeCase, body: CaseIn, only_sent: bool) -> dict:
    """Copy the request onto the case. Returns what changed, for the audit trail."""
    values = body.model_dump(exclude_unset=only_sent)
    changed = {}
    if "next_expected_milestone" in values:
        step = values.pop("next_expected_milestone")
        case.milestones = [m for m in case.milestones if m.milestone_type != "next_expected"]
        if step:
            case.milestones.append(
                CaseMilestone(
                    milestone_type="next_expected",
                    description=step["text"],
                    due_date=step["date"],
                    status="open",
                )
            )
        changed["next_expected_milestone"] = "changed"
    if "open_tasks" in values:
        values.pop("open_tasks")
        case.open_tasks = [t.model_dump(mode="json") for t in body.open_tasks]
        changed["open_tasks"] = "changed"
    for name, value in values.items():
        value = value or None if name == "case_owner" else value
        old = getattr(case, name)
        if old != value:
            changed[name] = "changed" if name == "notes" else {"before": _plain(old), "after": _plain(value)}
            setattr(case, name, value)
    return changed


def _plain(value):
    return value.isoformat() if isinstance(value, date) else value


def _create(db: Db, body: CaseIn) -> ExchangeCase:
    case = ExchangeCase(open_tasks=[], last_updated_at=now())
    _apply(case, body, only_sent=False)
    db.add(case)
    db.flush()
    refresh_case(db, case)
    return case


@router.get("/exchange-cases")
def list_cases(
    db: Db,
    _: CurrentUser,
    q: str = "",
    exchange_type: str = "",
    severity: str = "",
    manual_review: bool = False,
) -> list[dict]:
    refresh_all(db)
    found = []
    for case in db.scalars(select(ExchangeCase).order_by(ExchangeCase.id)):
        row = summary(case)
        severities = {x.severity for x in case.exceptions if x.status in ACTIVE}
        if q.strip().lower() not in f"{row['ref']} {case.case_owner or ''} {case.notes}".lower():
            continue
        if exchange_type and case.exchange_type != exchange_type:
            continue
        if severity == "none" and severities:
            continue
        if severity and severity != "none" and severity not in severities:
            continue
        if manual_review and not row["manual_review_required"]:
            continue
        found.append(row)
    return found


@router.post("/exchange-cases", status_code=201)
def create_case(body: CaseIn, db: Db, user: CurrentUser) -> dict:
    case = _create(db, body)
    audit(db, user, "exchange_case", case.id, "created")
    db.commit()
    return detail(db, case)


@router.post("/exchange-cases/import")
def import_cases(file: UploadFile, db: Db, user: CurrentUser) -> dict:
    good, rejected = csv_import.parse(file, "cases", CaseIn)
    for body in good:
        audit(db, user, "exchange_case", _create(db, body).id, "imported")
    db.commit()
    return {"imported": len(good), "rejected": len(rejected), "rejected_rows": rejected}


@router.get("/exchange-cases/{case_id}")
def get_case(case_id: int, db: Db, _: CurrentUser) -> dict:
    refresh_all(db)
    return detail(db, get_or_404(db, case_id))


@router.patch("/exchange-cases/{case_id}")
def edit_case(case_id: int, body: CasePatch, db: Db, user: CurrentUser) -> dict:
    case = get_or_404(db, case_id, lock=True)
    changed = _apply(case, body, only_sent=True)
    # Saving counts as an update even if nothing changed: staff looked at the case.
    case.last_updated_at = now()
    refresh_case(db, case)
    if changed:
        clear_explanations(case)
    audit(db, user, "exchange_case", case.id, "edited", **changed)
    db.commit()
    return detail(db, case)


@router.post("/exchange-cases/{case_id}/calculate")
def calculate_case(case_id: int, db: Db, user: CurrentUser) -> dict:
    case = get_or_404(db, case_id, lock=True)
    refresh_case(db, case)
    audit(db, user, "exchange_case", case.id, "calculated", rule_version=case.calculations[-1].rule_version)
    db.commit()
    return detail(db, case)


@router.post("/exchange-cases/{case_id}/evaluate")
def evaluate_case(case_id: int, db: Db, user: CurrentUser) -> dict:
    """Run the rules, then ask the AI to explain active flags. The flags are saved even if the AI fails."""
    case = get_or_404(db, case_id, lock=True)
    refresh_case(db, case)
    audit(db, user, "exchange_case", case.id, "evaluated")
    db.commit()
    try:
        explain_case(db, case)
    except LLMError as exc:
        audit(db, user, "exchange_case", case_id, "explanation_failed", reason=exc.code)
        db.commit()
        raise HTTPException(503, {"message": str(exc), "code": exc.code, "retryable": True}) from exc
    return detail(db, case)


@router.post("/exchange-cases/{case_id}/overrides")
def override_deadline(case_id: int, body: OverrideIn, db: Db, user: CurrentUser) -> dict:
    case = get_or_404(db, case_id, lock=True)
    if body.value is None and not latest_override(case, body.field):
        raise HTTPException(409, "There is no override to remove.")
    start = case.relinquished_transfer_date
    limit = timedelta(days=MAX_OVERRIDE_DAYS)
    if body.value and start and not start <= body.value <= start + limit:
        raise HTTPException(422, "The date must be on or after the transfer date and within two years of it.")
    if body.value and not start and abs(body.value - today()) > limit:
        raise HTTPException(422, "The date must be within two years of today.")
    refresh_case(db, case)
    calc = case.calculations[-1]
    original = calc.identification_deadline if body.field == "identification" else calc.completion_deadline
    case.overrides.append(
        DeadlineOverride(
            field=body.field,
            original_value=original,
            override_value=body.value,
            reason=body.reason,
            rule_version=calc.rule_version,
            user_name=user.name,
        )
    )
    case.last_updated_at = now()
    db.flush()
    refresh_case(db, case)
    audit(
        db,
        user,
        "exchange_case",
        case.id,
        "deadline_overridden" if body.value else "override_removed",
        field=body.field,
        calculated=_plain(original),
        override=_plain(body.value),
        reason=body.reason,
    )
    db.commit()
    return detail(db, case)


@router.get("/exceptions")
def list_exceptions(db: Db, _: CurrentUser, severity: str = "", status: str = "active") -> list[dict]:
    refresh_all(db)
    query = select(CaseException)
    if status == "active":
        query = query.where(CaseException.status.in_(ACTIVE))
    elif status != "all":
        query = query.where(CaseException.status == status)
    if severity:
        query = query.where(CaseException.severity == severity)
    return [exception_view(x) for x in sorted(db.scalars(query), key=by_severity)]


@router.patch("/exceptions/{exception_id}")
def handle_exception(exception_id: int, body: ExceptionPatch, db: Db, user: CurrentUser) -> dict:
    x = db.get(CaseException, exception_id)
    if x is None:
        raise HTTPException(404, "Exception not found.")
    if x.status == "cleared":
        raise HTTPException(409, "The rules no longer raise this exception, so it is closed.")
    if body.status == "resolved" and not (body.note or x.note):
        raise HTTPException(422, "Add a note saying how this was resolved.")
    before, x.status = x.status, body.status
    if body.note:
        x.note = body.note
    x.handled_by = user.name
    x.resolved_at = now() if body.status == "resolved" else None
    action = {"open": "reopened", "acknowledged": "acknowledged", "resolved": "resolved"}[body.status]
    audit(db, user, "exception", x.id, action, rule=x.rule_id, before=before, note=body.note)
    db.commit()
    return exception_view(x)
