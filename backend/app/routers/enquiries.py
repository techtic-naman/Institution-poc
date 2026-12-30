from datetime import date

from fastapi import APIRouter, HTTPException, UploadFile
from sqlalchemy import select

from app import csv_import
from app.auth import CurrentUser, Db
from app.llm import LLMError
from app.models import AuditEvent, Enquiry, now
from app.rules_config import Thresholds
from app.schemas import EnquiryIn, EnquiryPatch
from app.services import analyse_enquiry, assess, audit, iso, thresholds, today

router = APIRouter(prefix="/api/enquiries", tags=["enquiries"])


def ref(e: Enquiry) -> str:
    return f"ENQ-{e.id:04d}"


def summary(e: Enquiry, limits: Thresholds, as_of: date) -> dict:
    a = assess(e, limits, as_of)
    return {
        "id": e.id,
        "ref": ref(e),
        "received_at": iso(e.received_at),
        "source_channel": e.source_channel,
        "referral_partner_name": e.referral_partner_name,
        "contact_name": e.contact_name,
        "status": e.status,
        "classification": a["classification"],
        "property_location": a["fields"]["property_location"]["value"],
        "expected_closing_date": a["fields"]["expected_closing_date"]["value"],
        "priority": a["priority"],
        "missing_count": len(a["missing_information"]),
        "needs_human_review": a["needs_human_review"],
    }


def detail(db: Db, e: Enquiry) -> dict:
    limits, as_of = thresholds(db), today()
    a = e.analyses[-1] if e.analyses else None
    events = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.entity == "enquiry", AuditEvent.entity_id == e.id)
        .order_by(AuditEvent.id.desc())
    )
    return {
        **summary(e, limits, as_of),
        **assess(e, limits, as_of),
        "contact_email": e.contact_email,
        "contact_phone": e.contact_phone,
        "contact_role": e.contact_role,
        "exchange_type": e.exchange_type,
        "currency": e.currency,
        "narrative": e.narrative,
        "reviewed_by": e.reviewed_by,
        "reviewed_at": iso(e.reviewed_at),
        "email_draft": e.edited_draft if e.edited_draft is not None else (a.email_draft if a else ""),
        "email_draft_edited": e.edited_draft is not None,
        "analysis": {
            "confidence": a.confidence,
            "evidence": a.evidence_json,
            "recommended_actions": a.actions_json,
            "model": a.model,
            "prompt_version": a.prompt_version,
            "created_at": iso(a.created_at),
            "run_count": len(e.analyses),
        }
        if a
        else None,
        "history": [
            {"at": iso(v.timestamp), "by": v.actor_name, "action": v.action, "details": v.details}
            for v in events
        ],
    }


def get_or_404(db: Db, enquiry_id: int) -> Enquiry:
    e = db.get(Enquiry, enquiry_id)
    if e is None:
        raise HTTPException(404, "Enquiry not found.")
    return e


def _create(body: EnquiryIn) -> Enquiry:
    return Enquiry(**body.model_dump(), received_at=now(), status="new", confirmed={})


@router.get("")
def list_enquiries(
    db: Db,
    _: CurrentUser,
    q: str = "",
    classification: str = "",
    priority: str = "",
    status: str = "",
    needs_review: bool = False,
) -> list[dict]:
    limits, as_of = thresholds(db), today()
    found = []
    for e in db.scalars(select(Enquiry).order_by(Enquiry.received_at.desc(), Enquiry.id.desc())):
        row = summary(e, limits, as_of)
        words = " ".join(
            str(v or "")
            for v in (
                row["ref"],
                e.contact_name,
                e.referral_partner_name,
                row["property_location"],
                e.narrative,
            )
        )
        if q.strip().lower() not in words.lower():
            continue
        if classification and row["classification"]["value"] != classification:
            continue
        if priority and row["priority"]["label"] != priority:
            continue
        if status and e.status != status:
            continue
        if needs_review and not row["needs_human_review"]:
            continue
        found.append(row)
    return found


@router.post("", status_code=201)
def create_enquiry(body: EnquiryIn, db: Db, user: CurrentUser) -> dict:
    e = _create(body)
    db.add(e)
    db.flush()
    audit(db, user, "enquiry", e.id, "created")
    db.commit()
    return detail(db, e)


@router.post("/import")
def import_enquiries(file: UploadFile, db: Db, user: CurrentUser) -> dict:
    good, rejected = csv_import.parse(file, "enquiries", EnquiryIn)
    rows = [_create(b) for b in good]
    db.add_all(rows)
    db.flush()
    for e in rows:
        audit(db, user, "enquiry", e.id, "imported")
    db.commit()
    return {"imported": len(rows), "rejected": len(rejected), "rejected_rows": rejected}


@router.get("/{enquiry_id}")
def get_enquiry(enquiry_id: int, db: Db, _: CurrentUser) -> dict:
    return detail(db, get_or_404(db, enquiry_id))


@router.post("/{enquiry_id}/analyze")
def analyze_enquiry(enquiry_id: int, db: Db, user: CurrentUser) -> dict:
    e = get_or_404(db, enquiry_id)
    try:
        analyse_enquiry(db, e)
    except LLMError as exc:
        audit(db, user, "enquiry", enquiry_id, "analysis_failed", reason=exc.code)
        db.commit()
        raise HTTPException(503, {"message": str(exc), "code": exc.code, "retryable": True}) from exc
    audit(
        db,
        user,
        "enquiry",
        e.id,
        "analysed",
        model=e.analyses[-1].model,
        prompt=e.analyses[-1].prompt_version,
    )
    db.commit()
    return detail(db, e)


@router.patch("/{enquiry_id}")
def edit_enquiry(enquiry_id: int, body: EnquiryPatch, db: Db, user: CurrentUser) -> dict:
    e = get_or_404(db, enquiry_id)
    sent = body.model_dump(mode="json", exclude_unset=True)
    reviewed = sent.pop("reviewed", None)
    if "email_draft" in sent:
        # None goes back to the AI draft.
        e.edited_draft = sent.pop("email_draft")
        audit(db, user, "enquiry", e.id, "draft_edited")
    if sent:
        before = assess(e, thresholds(db), today())
        shown = {
            **{k: v["value"] for k, v in before["fields"].items()},
            "classification": before["classification"]["value"],
        }
        at = now().isoformat()
        e.confirmed = {**e.confirmed, **{k: {"value": v, "by": user.name, "at": at} for k, v in sent.items()}}
        for name, value in sent.items():
            action = "field_confirmed" if value == shown[name] else "field_edited"
            audit(db, user, "enquiry", e.id, action, field=name, before=shown[name], after=value)
    if reviewed is not None:
        if reviewed and not e.analyses:
            raise HTTPException(409, "Analyse the enquiry before marking it as reviewed.")
        e.status = "reviewed" if reviewed else ("analysed" if e.analyses else "new")
        e.reviewed_by, e.reviewed_at = (user.name, now()) if reviewed else (None, None)
        audit(db, user, "enquiry", e.id, "marked_reviewed" if reviewed else "review_reopened")
    db.commit()
    return detail(db, e)
