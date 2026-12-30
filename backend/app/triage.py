"""Enquiry triage. The AI classifies, copies wording and drafts text; code does everything else.

Code reads the values, finds the gaps, sets the priority and decides what needs human review.
"""

import json
import re
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher

from pydantic import BaseModel, Field

from app import llm
from app.enums import Classification, Stage
from app.rules_config import Thresholds, prompt, rules
from app.text_facts import (
    amount,
    blocked_phrases,
    exact_date,
    find_amounts,
    find_dates,
    find_day_counts,
    quoted_in,
    unsupported,
)
from app.us_states import OTHER_NAMES, US_STATES, WORD_CODES

PROMPT_NAME = "enquiry_triage"
CORE_FACTS = ["property_location", "estimated_value", "expected_closing_date", "transaction_stage"]
FACTS = CORE_FACTS + ["closing_timing_text", "relinquished_sale_status", "improvement_scope"]

FALLBACK_DRAFT = (
    "Hi [Contact name],\n\nThank you for getting in touch. We have "
    "received your enquiry and a member of our team "
    "will review it and follow up shortly.\n\nKind regards,\n[Staff name]"
)


class TriageOutput(BaseModel):
    """What the model must return. Unknown fields and enum values are rejected."""

    model_config = {"extra": "forbid"}

    classification: Classification
    confidence: float = Field(ge=0, le=1)
    classification_evidence: list[str]
    property_location: str | None
    estimated_value_text: str | None
    closing_text: str | None
    transaction_stage: Stage
    relinquished_sale_status_text: str | None
    improvement_scope_text: str | None
    contradictions: list[str]
    recommended_actions: list[str]
    email_draft: str


@dataclass
class Triage:
    classification: str
    confidence: float
    evidence: list[str]
    facts: dict
    fact_evidence: dict[str, str]
    contradictions: list[str]
    recommended_actions: list[str]
    email_draft: str
    # Things code rejected in the AI answer. Any entry sends the enquiry to human review.
    warnings: list[str] = field(default_factory=list)
    attempts: int = 1
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0


def _words_for(city: str, narrative: str) -> str | None:
    """The wording in the enquiry that names this city, allowing for a small typing mistake."""
    exact = re.search(rf"\b{re.escape(city)}(?!\w)", narrative, re.I)
    if exact:
        return exact[0]
    if len(city) < 5:
        return None
    words = list(re.finditer(r"[^\s,;:()]+", narrative))
    size = len(city.split())
    for i in range(len(words) - size + 1):
        found = narrative[words[i].start() : words[i + size - 1].end()].strip(".\"'")
        if found[:1].lower() == city[:1].lower() and (
            SequenceMatcher(None, found.lower(), city.lower()).ratio() >= 0.85
        ):
            return found
    return None


def _names_state(state: str, wording: str, narrative: str) -> bool:
    """True if the enquiry itself names the state. Words such as "or" and "in" are not states."""
    code = next((k for k, v in US_STATES.items() if state.lower() in (k.lower(), v.lower())), None)
    if code is None:
        return False
    name, city = US_STATES[code], re.escape(wording)
    shouting = narrative.isupper()  # upper case says nothing if everything is upper case
    for m in re.finditer(rf"\b{city}(?P<comma>,?)\s+(?P<code>{code})\b(?P<rest>.?\s*\w?)", narrative, re.I):
        ends = not re.search(r"[^\W\d]", m["rest"])
        if code not in WORD_CODES or (m["code"].isupper() and not shouting) or (m["comma"] and ends):
            return True
    if code in WORD_CODES:
        # Away from the city, "OK" or "IN" counts only when written like the end of an address.
        if not shouting and re.search(rf"\w,\s+{code}(?=\s*(?:[.;)\d]|$))", narrative):
            return True
    elif re.search(rf"\b{code}\b", narrative):
        return True
    if re.search(rf"\b{code[0]}\.\s?{code[1]}\.", narrative):
        return True
    if any(re.search(rf"\b{re.escape(o)}", narrative) for o in OTHER_NAMES.get(code, [])):
        return True
    # "Kansas City" does not say Kansas. "New York" does say New York.
    rest = narrative if wording.lower() == name.lower() else re.sub(rf"\b{city}", " ", narrative, flags=re.I)
    return bool(re.search(rf"(?<!west )\b{name}\b", rest, re.I))


def _located(location: str, narrative: str) -> tuple[str, str] | None:
    """Return (location, wording found), keeping the state only if the enquiry states it."""
    city, _, state = (part.strip() for part in location.partition(","))
    wording = _words_for(city, narrative) if city else None
    if not wording:
        return None
    if state and _names_state(state, wording, narrative):
        together = re.search(rf"\b{re.escape(wording)},?\s+{re.escape(state)}\b", narrative, re.I)
        return location, together[0] if together else wording
    return city, wording


def unread_dates(narrative: str, closing: str | None, received_on: date) -> list[date]:
    """Upcoming dates in the text that come before the closing date, or all of them if none was read."""
    used = date.fromisoformat(closing) if closing else None
    found = {d for d in find_dates(narrative, received_on) if d >= received_on}
    return sorted(d for d in found if used is None or d < used)


def _long(d: date) -> str:
    return f"{d:%B} {d.day}, {d.year}"


def read_facts(out: TriageOutput, narrative: str, received_on: date) -> tuple[dict, dict, list[str]]:
    """Turn copied wording into values. Wording that is not in the narrative is dropped, never trusted."""
    facts: dict = {name: None for name in FACTS}
    evidence: dict[str, str] = {}
    warnings: list[str] = []

    def quote(text: str | None, label: str) -> str | None:
        if not text or not text.strip():
            return None
        if quoted_in(text, narrative):
            return text.strip()
        warnings.append(f"The AI gave a {label} that is not in the enquiry, so it was left blank.")
        return None

    if out.property_location:
        found = _located(out.property_location, narrative)
        if found:
            facts["property_location"], evidence["property_location"] = found
            city = found[0].partition(",")[0]
            if re.sub(r"\W", "", city).lower() not in re.sub(r"\W", "", found[1]).lower():
                warnings.append(
                    f"The enquiry says \u201c{found[1]}\u201d. It was read as {city}. Check this."
                )
        else:
            warnings.append("The AI gave a location that is not in the enquiry, so it was left blank.")

    value_text = quote(out.estimated_value_text, "value")
    if value_text:
        facts["estimated_value"] = amount(value_text)
        evidence["estimated_value"] = value_text
        if facts["estimated_value"] is None:
            warnings.append(f"The value \u201c{value_text}\u201d could not be read as one amount.")

    stage = out.transaction_stage
    closing_text = quote(out.closing_text, "closing date")
    if closing_text:
        closing = exact_date(closing_text, received_on, past=stage == "sold")
        if closing:
            facts["expected_closing_date"] = closing.isoformat()
            evidence["expected_closing_date"] = closing_text
        else:
            facts["closing_timing_text"] = closing_text
            evidence["closing_timing_text"] = closing_text
    unread = unread_dates(narrative, facts["expected_closing_date"], received_on)
    if unread:
        warnings.append(f"The enquiry mentions {_long(unread[0])}. Check whether that is the closing date.")
    # "Closing scheduled" means an exact date is known; "under contract" means it is not.
    if stage in ("under_contract", "closing_scheduled"):
        stage = "closing_scheduled" if facts["expected_closing_date"] else "under_contract"
    facts["transaction_stage"] = stage

    if out.classification == "reverse_exchange":
        facts["relinquished_sale_status"] = quote(out.relinquished_sale_status_text, "sale status")
    if out.classification == "improvement_exchange":
        facts["improvement_scope"] = quote(out.improvement_scope_text, "scope of works")
    for name in ("relinquished_sale_status", "improvement_scope"):
        if facts[name]:
            evidence[name] = facts[name]
    return facts, evidence, warnings


def text_problems(texts: list[str], narrative: str, form: dict, received_on: date) -> list[str]:
    """Dates, amounts or promises in AI-written text that the enquiry does not support."""
    dates = find_dates(narrative, received_on) + find_dates(narrative, received_on, past=True)
    amounts = find_amounts(narrative)
    if form.get("expected_closing_date"):
        dates.append(date.fromisoformat(str(form["expected_closing_date"])))
    if form.get("estimated_value") is not None:
        amounts.append(round(float(form["estimated_value"])))
    joined = "\n".join(texts)
    counts = find_day_counts(narrative)
    return unsupported(joined, received_on, dates, amounts, counts) + blocked_phrases(joined)


def build_prompt(narrative: str, form: dict) -> str:
    """Contact name, email and phone are never included. JSON encoding keeps the text inside its tag."""
    known = {
        k: v for k, v in form.items() if v not in (None, "", "unknown") and k in (*CORE_FACTS, "contact_role")
    }
    payload = json.dumps({"narrative": narrative, "form_fields": known}, default=str)
    return "<enquiry>\n" + payload.replace("<", "\\u003c") + "\n</enquiry>"


def analyse(narrative: str, form: dict, received_on: date) -> Triage:
    """Raises llm.LLMError if no usable answer comes back."""
    system, _ = prompt(PROMPT_NAME)
    base = build_prompt(narrative, form)
    result = llm.extract(base, TriageOutput, system)
    attempts, used = 1, [result]
    out = result.output
    problems = text_problems([*out.recommended_actions, out.email_draft], narrative, form, received_on)
    if problems:
        # One retry. The note is ours; it holds no source text beyond the rejected snippets.
        attempts = 2
        note = "\n\nA previous answer was rejected because its email or actions contained: " + "; ".join(
            problems[:5]
        )
        result = llm.extract(base + note + ". Leave these out.", TriageOutput, system)
        used.append(result)
        out = result.output

    facts, evidence, warnings = read_facts(out, narrative, received_on)
    draft, actions = out.email_draft.strip(), [a.strip() for a in out.recommended_actions if a.strip()]
    if not draft or text_problems([draft], narrative, form, received_on):
        draft = FALLBACK_DRAFT
        warnings.append("The AI email draft contained unsupported content, so a standard draft is shown.")
    kept = [a for a in actions if not text_problems([a], narrative, form, received_on)]
    if len(kept) < len(actions):
        warnings.append("An AI suggested action contained unsupported content, so it was removed.")
    contradictions = [c.strip() for c in out.contradictions if c.strip()]
    shown = [c for c in contradictions if not text_problems([c], narrative, form, received_on)]
    if len(shown) < len(contradictions):
        warnings.append("The AI found statements that may not agree. Read the enquiry text to check.")

    return Triage(
        classification=out.classification,
        confidence=out.confidence,
        evidence=[q for q in out.classification_evidence if quoted_in(q, narrative)],
        facts=facts,
        fact_evidence=evidence,
        contradictions=shown,
        recommended_actions=kept or ["Review the enquiry and contact the sender for the missing details."],
        email_draft=draft,
        warnings=warnings,
        attempts=attempts,
        input_tokens=sum(r.input_tokens for r in used),
        output_tokens=sum(r.output_tokens for r in used),
        latency_ms=sum(r.latency_ms for r in used),
    )


def missing_information(classification: str | None, facts: dict) -> list[str]:
    gaps = [name for name in CORE_FACTS if facts.get(name) in (None, "", "unknown")]
    if classification in (None, "general_consultation", "other_unclear"):
        gaps.append("exchange_type")
    if classification == "reverse_exchange" and not facts.get("relinquished_sale_status"):
        gaps.append("relinquished_sale_status")
    if classification == "improvement_exchange" and not facts.get("improvement_scope"):
        gaps.append("improvement_scope")
    return gaps


def gap_reasons(gaps: list[str]) -> list[dict]:
    return [{"field": g, "reason": rules()["enquiry_gaps"][g]} for g in gaps]


def priority(
    facts: dict, gaps: list[str], t: Thresholds, today: date, unread: list[date] | None = None
) -> tuple[str, list[str]]:
    """The urgency rule. Returns the label and the reasons shown to staff.

    `unread` holds dates in the text that nobody has confirmed as the closing date or ruled out.
    """
    label, reasons = _closing_priority(facts, gaps, t, today)
    near = [d for d in unread or [] if 0 <= (d - today).days <= t.near_closing_days]
    if label == "standard_review" and near:
        return "priority_review", [
            f"The enquiry mentions {_long(near[0])}, which is near. Check what it refers to."
        ]
    return label, reasons


def _closing_priority(facts: dict, gaps: list[str], t: Thresholds, today: date) -> tuple[str, list[str]]:
    raw = facts.get("expected_closing_date")
    closing = date.fromisoformat(str(raw)) if raw else None
    if facts.get("transaction_stage") == "sold" or (closing and closing < today):
        return "priority_review", ["The closing appears to have already happened."]
    if closing:
        days = (closing - today).days
        if days <= t.near_closing_days:
            when = "today" if days == 0 else f"in {days} day{'s' if days != 1 else ''}"
            near = f"Closing is {when} (within the {t.near_closing_days}-day window)."
            if gaps:
                return "urgent_review", [
                    near,
                    f"{len(gaps)} key fact{'s are' if len(gaps) > 1 else ' is'} missing.",
                ]
            return "priority_review", [near, "No key facts are missing."]
        return "standard_review", [
            f"Closing is in {days} days, outside the {t.near_closing_days}-day window."
        ]
    if facts.get("closing_timing_text") and facts.get("transaction_stage") != "exploring":
        return "priority_review", [
            f"Closing timing is given only loosely (\u201c{facts['closing_timing_text']}\u201d), "
            "so its urgency cannot be confirmed."
        ]
    return "standard_review", ["No closing date is given."]


def form_conflicts(form: dict, facts: dict) -> list[str]:
    """Differences between what was typed in the form and what the narrative says."""
    found = []
    typed, read = form.get("expected_closing_date"), facts.get("expected_closing_date")
    if typed and read and str(typed) != str(read):
        found.append(f"The form gives a closing date of {typed}, but the enquiry text says {read}.")
    typed, read = form.get("estimated_value"), facts.get("estimated_value")
    if typed is not None and read is not None and round(float(typed)) != round(float(read)):
        found.append("The estimated value in the form differs from the enquiry text.")
    typed, read = form.get("property_location"), facts.get("property_location")
    if typed and read and typed.split(",")[0].strip().lower() != read.split(",")[0].strip().lower():
        found.append("The property location in the form differs from the enquiry text.")
    return found


def review_reasons(
    classification: str, confidence: float, contradictions: list[str], conflicts: list[str], warnings: list[str],  # noqa: E501
    t: Thresholds,
) -> list[str]:  # fmt: skip
    """Why a person must look before relying on the AI answer. Empty means no special concern."""
    reasons = []
    if classification == "other_unclear":
        reasons.append("The type of enquiry is unclear.")
    if confidence * 100 < t.min_confidence_percent:
        reasons.append(f"The AI confidence is below {t.min_confidence_percent}%.")
    return reasons + contradictions + conflicts + warnings
