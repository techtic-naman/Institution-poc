"""Shared steps that read or write the database: audit, settings, deadlines, exceptions and AI runs."""

from datetime import date, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import explain, llm, triage
from app.config import settings
from app.deadlines import (
    CaseFacts,
    Deadlines,
    bought_first,
    calculate,
    completed,
    enabled_by_default,
)
from app.exception_rules import Flag, evaluate
from app.models import (
    AIRun,
    AppSetting,
    AuditEvent,
    CaseException,
    CaseMilestone,
    DeadlineCalculation,
    DeadlineOverride,
    Enquiry,
    EnquiryAnalysis,
    ExchangeCase,
    User,
    now,
)
from app.rules_config import THRESHOLD_NAMES, Thresholds, business_date, default_thresholds, prompt, rules

ACTIVE = ("open", "acknowledged")
DATE_RULE_SETTING = "date_rule_"
INPUT_FIELDS = (
    "exchange_type",
    "relinquished_transfer_date",
    "replacement_acquisition_date",
    "tax_return_due_date",
)


def today() -> date:
    return business_date(now())


def audit(db: Session, user: User | None, entity: str, entity_id: int | None, action: str, **details) -> None:
    db.add(
        AuditEvent(
            actor_id=user.id if user else None,
            actor_name=user.name if user else "System",
            entity=entity,
            entity_id=entity_id,
            action=action,
            details=details,
        )
    )


def thresholds(db: Session) -> Thresholds:
    changed = {s.name: s.value for s in db.scalars(select(AppSetting)) if s.name in THRESHOLD_NAMES}
    return Thresholds(**{**vars(default_thresholds()), **changed})


def date_rules(db: Session) -> frozenset[str]:
    """The proposed date rules that are switched on: config/rules.yaml, then any change in Demo admin."""
    enabled = set(enabled_by_default())
    for kind in rules()["proposed_date_rules"]:
        saved = db.get(AppSetting, DATE_RULE_SETTING + kind)
        if saved is not None:
            (enabled.add if saved.value else enabled.discard)(kind)
    return frozenset(enabled)


# --- Exchange cases ---


def case_facts(case: ExchangeCase) -> CaseFacts:
    return CaseFacts(
        exchange_type=case.exchange_type,
        case_owner=case.case_owner,
        relinquished_transfer_date=case.relinquished_transfer_date,
        replacement_acquisition_date=case.replacement_acquisition_date,
        tax_return_due_date=case.tax_return_due_date,
        identification_status=case.identification_status,
        identification_received_date=case.identification_received_date,
        replacement_property_status=case.replacement_property_status,
        last_updated_on=business_date(case.last_updated_at),
    )


def recalculate(db: Session, case: ExchangeCase, enabled: frozenset[str]) -> Deadlines:
    """Calculate the deadlines. A new row is stored only if the inputs or the rule version changed."""
    result = calculate(case_facts(case), enabled)
    inputs = {f: (v.isoformat() if isinstance(v := getattr(case, f), date) else v) for f in INPUT_FIELDS}
    last = case.calculations[-1] if case.calculations else None
    if last is None or last.inputs != inputs or last.rule_version != result.rule_version:
        case.calculations.append(
            DeadlineCalculation(
                inputs=inputs,
                identification_deadline=result.identification,
                completion_deadline=result.completion,
                shortened=result.shortened,
                basis=result.basis,
                rule_version=result.rule_version,
            )
        )
        db.flush()
    return result


def latest_override(case: ExchangeCase, field: str) -> DeadlineOverride | None:
    rows = [o for o in case.overrides if o.field == field]
    return rows[-1] if rows and rows[-1].override_value else None


def is_outdated(case: ExchangeCase, override: DeadlineOverride) -> bool:
    """True if the main case dates, or the calculated deadlines, changed after the override was made."""
    before = [c for c in case.calculations if c.created_at <= override.created_at][-1]
    current = case.calculations[-1]
    basis = ("exchange_type", "relinquished_transfer_date", "tax_return_due_date")
    return (
        any(before.inputs[f] != current.inputs[f] for f in basis)
        or before.identification_deadline != current.identification_deadline
        or before.completion_deadline != current.completion_deadline
    )


def active_override(case: ExchangeCase, field: str) -> DeadlineOverride | None:
    """The override in force. An outdated one is set aside until staff enter it again."""
    override = latest_override(case, field)
    return None if override is None or is_outdated(case, override) else override


def deadlines_in_force(case: ExchangeCase) -> tuple[date | None, date | None]:
    """The calculated dates, or the staff override where there is one."""
    calc = case.calculations[-1]
    first, second = active_override(case, "identification"), active_override(case, "completion")
    return (
        first.override_value if first else calc.identification_deadline,
        second.override_value if second else calc.completion_deadline,
    )


def sync_milestones(case: ExchangeCase) -> None:
    identification, completion = deadlines_in_force(case)
    confirmed = case.identification_status == "received_confirmed"
    facts = case_facts(case)
    parked, done = bought_first(facts), completed(facts, today())
    if not parked:
        last_step = "Replacement property purchase closed"
    elif case.exchange_type == "reverse":
        last_step = "Sale of the current property closed"
    else:
        last_step = "Sale closed and improved property received"
    wanted = {
        "identification": (
            "Identification of the property to be sold received"
            if parked
            else "Replacement property identification received",
            identification,
            "confirmed" if confirmed else "open",
            case.identification_received_date if confirmed else None,
        ),
        "completion": (
            last_step,
            completion,
            "confirmed" if done else "open",
            (case.relinquished_transfer_date if parked else case.replacement_acquisition_date)
            if done
            else None,
        ),
    }
    existing = {m.milestone_type: m for m in case.milestones}
    for kind, (description, due, status, confirmed_at) in wanted.items():
        row = existing.get(kind)
        if row is None:
            row = CaseMilestone(milestone_type=kind)
            case.milestones.append(row)
        row.description, row.due_date, row.status, row.confirmed_at = description, due, status, confirmed_at


def _forget_explanation(row: CaseException) -> None:
    row.ai_explanation = row.ai_action = row.ai_prompt_version = row.ai_generated_at = None


def clear_explanations(case: ExchangeCase) -> None:
    """After an edit, the AI text may quote facts that are no longer true."""
    for row in case.exceptions:
        if row.status in ACTIVE:
            _forget_explanation(row)


def refresh_case(
    db: Session, case: ExchangeCase, limits: Thresholds | None = None, enabled: frozenset[str] | None = None
) -> None:
    """Calculate deadlines, then bring the stored exceptions in line with what the rules say today."""
    as_of = today()
    enabled = date_rules(db) if enabled is None else enabled
    recalculate(db, case, enabled)
    sync_milestones(case)
    flags = evaluate(case_facts(case), *deadlines_in_force(case), limits or thresholds(db), as_of, enabled)
    by_key = {f.key: f for f in flags}
    for row in case.exceptions:
        if row.status == "cleared":
            continue
        flag = by_key.pop(row.problem_key, None)
        if flag is None:
            row.status, row.resolved_at = "cleared", row.resolved_at or now()
            audit(db, None, "exception", row.id, "cleared", rule=row.rule_id, case_id=case.id)
        elif row.reason != flag.reason:
            # Same problem, newer facts (for example one day closer). The old AI text no longer fits.
            row.reason, row.severity = flag.reason, flag.severity
            _forget_explanation(row)
    for flag in by_key.values():
        case.exceptions.append(
            CaseException(
                rule_id=flag.rule_id, severity=flag.severity, problem_key=flag.key, reason=flag.reason
            )
        )
    case.evaluated_on = as_of
    db.flush()


def refresh_all(db: Session, force: bool = False) -> None:
    """Re-run the rules for cases not checked yet today, so counts are right as days pass."""
    # The row lock stops two requests from raising the same exception twice.
    query = select(ExchangeCase).with_for_update()
    if not force:
        query = query.where(or_(ExchangeCase.evaluated_on.is_(None), ExchangeCase.evaluated_on != today()))
    limits, enabled = thresholds(db), date_rules(db)
    for case in db.scalars(query):
        refresh_case(db, case, limits, enabled)
    db.commit()


def explain_case(db: Session, case: ExchangeCase) -> None:
    """Add AI explanations to active flags that have none. Raises LLMError; the flags stay as they are."""
    rows = [e for e in case.exceptions if e.status in ACTIVE and not e.ai_explanation]
    if not rows:
        return
    flags = [Flag(r.rule_id, r.severity, r.reason, r.problem_key) for r in rows]
    run = AIRun(
        module="exception_explanation",
        record_id=case.id,
        provider=llm.PROVIDER,
        model=settings.llm_model,
        prompt_version=prompt(explain.PROMPT_NAME)[1],
    )
    facts, dates, notes, as_of = case_facts(case), deadlines_in_force(case), case.notes, today()
    reasons = [r.reason for r in rows]
    db.commit()  # do not hold a transaction open while waiting for the AI
    try:
        result = explain.explain(facts, *dates, notes, flags, as_of)
    except llm.LLMError as exc:
        run.status = exc.code
        db.add(run)
        db.commit()
        raise
    run.attempts, run.input_tokens = result.attempts, result.input_tokens
    run.output_tokens, run.latency_ms = result.output_tokens, result.latency_ms
    run.status = "ok" if all(result.items) else "partly_rejected"
    db.add(run)
    for row, reason, item in zip(rows, reasons, result.items, strict=True):
        db.refresh(row)
        # Skip rejected text, and flags that changed while the AI was answering.
        if item and row.reason == reason:
            row.ai_explanation, row.ai_action = item.why_flagged, item.suggested_action
            row.ai_prompt_version, row.ai_generated_at = run.prompt_version, now()
    db.commit()
    if not any(result.items):
        raise llm.LLMError("invalid_output")


# --- Enquiries ---


def form_values(e: Enquiry) -> dict:
    """What was typed in the form, as plain values."""
    return {
        "property_location": e.property_location,
        "estimated_value": e.estimated_value,
        "expected_closing_date": e.expected_closing_date.isoformat() if e.expected_closing_date else None,
        "transaction_stage": None if e.transaction_stage == "unknown" else e.transaction_stage,
        "contact_role": e.contact_role,
    }


def assess(e: Enquiry, limits: Thresholds, as_of: date) -> dict:
    """The current view of an enquiry. Order of trust: staff-confirmed, then form, then AI."""
    analysis = e.analyses[-1] if e.analyses else None
    form = form_values(e)
    ai = analysis.facts_json if analysis else {}
    evidence = analysis.fact_evidence_json if analysis else {}
    fields: dict[str, dict] = {}
    for name in triage.FACTS:
        if name in e.confirmed:
            entry = {"source": "staff_confirmed", **e.confirmed[name]}
        elif form.get(name) not in (None, ""):
            entry = {"source": "user_entered", "value": form[name]}
        elif ai.get(name) not in (None, "", "unknown"):
            entry = {"source": "ai_extracted", "value": ai[name]}
        else:
            entry = {"source": "none", "value": None}
        entry["evidence"] = evidence.get(name)
        entry["ai_value"] = ai.get(name)
        fields[name] = entry

    typed_type = e.exchange_type if e.exchange_type not in (None, "unknown") else None
    if "classification" in e.confirmed:
        kind = {"source": "staff_confirmed", **e.confirmed["classification"]}
    elif analysis:
        kind = {"source": "ai_extracted", "value": analysis.classification}
    elif typed_type:
        kind = {"source": "user_entered", "value": f"{typed_type}_exchange"}
    else:
        kind = {"source": "none", "value": None}

    facts = {name: f["value"] for name, f in fields.items()}
    gaps = triage.missing_information(kind["value"], facts)
    unread: list[date] = []
    if fields["expected_closing_date"]["source"] != "staff_confirmed":
        received = business_date(e.received_at)
        unread = triage.unread_dates(e.narrative, facts["expected_closing_date"], received)
        # The form and the text disagree: use the earlier date until staff settle it.
        read = ai.get("expected_closing_date")
        if read and facts["expected_closing_date"] and read < facts["expected_closing_date"]:
            facts["expected_closing_date"] = read
    label, why = triage.priority(facts, gaps, limits, as_of, unread)
    if analysis is None and label == "standard_review":
        # Nobody has read the text yet, so do not suggest that it can wait.
        label, why = "not_assessed", ["The enquiry text has not been analysed yet, so it may be urgent."]
    review: list[str] = []
    if analysis:
        conflicts = triage.form_conflicts(form, ai)
        if typed_type and analysis.classification != f"{typed_type}_exchange":
            conflicts.append(f"The form says {typed_type}, but the AI read the enquiry differently.")
        review = triage.review_reasons(
            analysis.classification,
            analysis.confidence,
            analysis.contradictions_json,
            conflicts,
            analysis.warnings_json,
            limits,
        )
    return {
        "classification": kind,
        "fields": fields,
        "missing_information": triage.gap_reasons(gaps),
        "priority": {"label": label, "reasons": why},
        "needs_human_review": bool(review) and e.status != "reviewed",
        "review_reasons": review,
    }


def analyse_enquiry(db: Session, e: Enquiry) -> None:
    """Run the AI and store the result. Raises LLMError; the enquiry itself is always kept."""
    version = prompt(triage.PROMPT_NAME)[1]
    run = AIRun(
        module="enquiry_triage",
        record_id=e.id,
        provider=llm.PROVIDER,
        model=settings.llm_model,
        prompt_version=version,
    )
    narrative, form, received = e.narrative, form_values(e), business_date(e.received_at)
    db.commit()  # do not hold a transaction open while waiting for the AI
    try:
        r = triage.analyse(narrative, form, received)
    except llm.LLMError as exc:
        run.status = exc.code
        if not e.analyses:
            e.status = "analysis_failed"
        db.add(run)
        db.commit()
        raise
    run.status, run.attempts, run.latency_ms = "ok", r.attempts, r.latency_ms
    run.input_tokens, run.output_tokens = r.input_tokens, r.output_tokens
    db.add(run)
    merged = {**r.facts, **{k: v for k, v in form.items() if k in r.facts and v not in (None, "")}}
    e.analyses.append(
        EnquiryAnalysis(
            model=settings.llm_model,
            prompt_version=version,
            classification=r.classification,
            confidence=r.confidence,
            evidence_json=r.evidence,
            facts_json=r.facts,
            fact_evidence_json=r.fact_evidence,
            gaps_json=triage.missing_information(r.classification, merged),
            contradictions_json=r.contradictions,
            warnings_json=r.warnings,
            actions_json=r.recommended_actions,
            email_draft=r.email_draft,
        )
    )
    # A new analysis has not been reviewed yet. Values staff confirmed earlier are kept.
    e.status, e.reviewed_by, e.reviewed_at = "analysed", None, None
    db.commit()


def iso(moment: datetime | None) -> str | None:
    return moment.isoformat() if moment else None
