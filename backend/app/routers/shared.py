"""Login, dashboard, daily report and demo admin."""

from collections import Counter
from datetime import timedelta

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select

from app import auth, csv_import, sample_data
from app.auth import AdminUser, CurrentUser, Db
from app.config import settings
from app.deadlines import completed
from app.exception_rules import SEVERITY_ORDER
from app.models import AIRun, AppSetting, CaseException, Enquiry, ExchangeCase, ReferralPartner, User
from app.routers import cases, enquiries
from app.rules_config import THRESHOLD_NAMES, business_date, default_thresholds, rules
from app.schemas import DateRulesIn, Login
from app.seed import reset_demo, seed_data
from app.services import (
    ACTIVE,
    DATE_RULE_SETTING,
    audit,
    case_facts,
    date_rules,
    deadlines_in_force,
    refresh_all,
    thresholds,
    today,
)

router = APIRouter(prefix="/api", tags=["shared"])


def user_view(u: User) -> dict:
    return {"name": u.name, "email": u.email, "role": u.role}


@router.post("/auth/login")
def login(body: Login, db: Db) -> dict:
    if not auth.configured():
        raise HTTPException(503, "Login is not set up. Set DEMO_PASSWORD and SESSION_SECRET in .env.")
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not auth.password_ok(body.password) or user is None:
        raise HTTPException(401, "The email or password is wrong.")
    return {"token": auth.make_token(user), "user": user_view(user)}


@router.get("/auth/demo")
def demo_login() -> dict:
    """The shared password for the login screen, only if SHOW_DEMO_PASSWORD is switched on."""
    return {"password": settings.demo_password if settings.show_demo_password else None}


@router.get("/auth/me")
def me(user: CurrentUser) -> dict:
    return user_view(user)


@router.get("/reference")
def reference(db: Db, _: CurrentUser) -> dict:
    """Fixed lists the screens need."""
    return {
        "referral_partners": [{"name": p.name, "type": p.type} for p in db.scalars(select(ReferralPartner))],
        "email_examples": seed_data()["email_examples"],
        "case_owners": sorted(
            {o for o in db.scalars(select(ExchangeCase.case_owner)) if o},
        ),
        "business_timezone": rules()["business_timezone"],
        "today": today(),
    }


@router.get("/dashboard/summary")
def dashboard(db: Db, _: CurrentUser) -> dict:
    refresh_all(db)
    limits, as_of = thresholds(db), today()
    leads = [enquiries.summary(e, limits, as_of) for e in db.scalars(select(Enquiry))]
    rows = list(db.scalars(select(ExchangeCase)))
    case_rows = [cases.summary(c) for c in rows]
    active = [x for c in rows for x in c.exceptions if x.status in ACTIVE]
    severities = Counter(x.severity for x in active)
    upcoming = []
    for c in rows:
        waiting = {
            "identification": c.identification_status != "received_confirmed",
            "completion": not completed(case_facts(c), as_of),
        }
        for kind, due in zip(("identification", "completion"), deadlines_in_force(c), strict=True):
            if due and waiting[kind] and as_of <= due <= as_of + timedelta(days=30):
                upcoming.append(
                    {
                        "case_id": c.id,
                        "case_ref": cases.ref(c),
                        "kind": kind,
                        "date": due,
                        "days": (due - as_of).days,
                        "proposed_rule": cases.uses_proposed_rule(c),
                    }
                )
    order = ["urgent_review", "not_assessed", "priority_review", "standard_review"]
    waiting = [r for r in leads if r["status"] != "reviewed"]
    waiting.sort(
        key=lambda r: (order.index(r["priority"]["label"]), not r["needs_human_review"], r["received_at"])
    )
    return {
        "as_of": as_of,
        "enquiries": {
            "total": len(leads),
            "by_status": Counter(r["status"] for r in leads),
            "by_priority": Counter(r["priority"]["label"] for r in leads),
            "by_classification": Counter(r["classification"]["value"] or "not_analysed" for r in leads),
            "needs_human_review": sum(r["needs_human_review"] for r in leads),
        },
        "cases": {
            "total": len(rows),
            "manual_review_required": sum(r["manual_review_required"] for r in case_rows),
            "with_exceptions": sum(bool(r["active_exceptions"]) for r in case_rows),
            "exceptions_by_severity": {s: severities.get(s, 0) for s in SEVERITY_ORDER},
        },
        "enquiries_to_review": waiting[:6],
        "top_exceptions": [cases.exception_view(x) for x in sorted(active, key=cases.by_severity)[:6]],
        "upcoming_deadlines": sorted(upcoming, key=lambda r: r["days"])[:8],
    }


@router.get("/reports/daily-exceptions")
def daily_exceptions(db: Db, _: CurrentUser) -> dict:
    refresh_all(db)
    as_of = today()
    rows = list(db.scalars(select(CaseException)))
    active = sorted((x for x in rows if x.status in ACTIVE), key=cases.by_severity)
    closed_today = [x for x in rows if x.resolved_at and business_date(x.resolved_at) == as_of]
    return {
        "date": as_of,
        "active": len(active),
        "cases_requiring_attention": len({x.case_id for x in active}),
        "new_today": sum(business_date(x.created_at) == as_of for x in rows),
        "acknowledged": sum(x.status == "acknowledged" for x in rows),
        "resolved_today": sum(x.status == "resolved" for x in closed_today),
        "cleared_today": sum(x.status == "cleared" for x in closed_today),
        "groups": [
            {"severity": s, "exceptions": [cases.exception_view(x) for x in active if x.severity == s]}
            for s in SEVERITY_ORDER
        ],
    }


@router.get("/templates/{kind}.csv")
def csv_template(kind: str, _: CurrentUser) -> Response:
    if kind not in csv_import.EXAMPLES:
        raise HTTPException(404, "No such template.")
    return Response(csv_import.template(kind), media_type="text/csv")


@router.get("/test-data.zip")
def test_data(_: CurrentUser) -> Response:
    """The made-up records behind the demo and the scores. Never includes records from the database."""
    try:
        return Response(sample_data.build_zip(today()), media_type="application/zip")
    except FileNotFoundError as exc:
        raise HTTPException(503, "The test data files are missing. Run `make data` on the server.") from exc


@router.get("/admin/settings")
def admin_settings(db: Db, _: CurrentUser) -> dict:
    current, defaults, limits = thresholds(db), default_thresholds(), rules()["threshold_limits"]
    runs = list(db.scalars(select(AIRun)))
    return {
        "thresholds": [
            {
                "name": n,
                "value": getattr(current, n),
                "default": getattr(defaults, n),
                "min": limits[n][0],
                "max": limits[n][1],
            }
            for n in THRESHOLD_NAMES
        ],
        "deadline_rule_version": rules()["deadline_rule_version"],
        "date_rules": [
            {"name": k, "enabled": k in date_rules(db), "version": v["version"]}
            for k, v in rules()["proposed_date_rules"].items()
        ],
        "exception_rules": [{"rule_id": k, **v} for k, v in rules()["exception_rules"].items()],
        "ai": {
            "model": settings.llm_model,
            "runs": len(runs),
            "failed": sum(r.status != "ok" for r in runs),
            "input_tokens": sum(r.input_tokens for r in runs),
            "output_tokens": sum(r.output_tokens for r in runs),
        },
    }


@router.put("/admin/thresholds")
def change_thresholds(body: dict[str, int], db: Db, user: AdminUser) -> dict:
    limits, before = rules()["threshold_limits"], vars(thresholds(db)).copy()
    for name, value in body.items():
        if name not in THRESHOLD_NAMES:
            raise HTTPException(422, f"Unknown threshold: {name}.")
        low, high = limits[name]
        if not low <= value <= high:
            raise HTTPException(422, f"{name.replace('_', ' ')} must be between {low} and {high}.")
    for name, value in body.items():
        db.merge(AppSetting(name=name, value=value))
        if before[name] != value:
            audit(
                db, user, "settings", None, "threshold_changed", name=name, before=before[name], after=value
            )
    db.flush()
    refresh_all(db, force=True)
    return admin_settings(db, user)


@router.put("/admin/date-rules")
def change_date_rules(body: DateRulesIn, db: Db, user: AdminUser) -> dict:
    """Switch a proposed date rule on or off. Every case is calculated again, and its history is kept."""
    before = date_rules(db)
    for kind, on in body.model_dump(exclude_none=True).items():
        db.merge(AppSetting(name=DATE_RULE_SETTING + kind, value=int(on)))
        if on != (kind in before):
            audit(db, user, "settings", None, "date_rule_changed", rule=kind, before=not on, after=on)
    db.flush()
    refresh_all(db, force=True)
    return admin_settings(db, user)


@router.post("/admin/reset")
def reset(db: Db, user: AdminUser) -> dict:
    return {"loaded": reset_demo(db, user)}
