"""AI explanations for flags that the rules have already raised."""

import json
import re
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel

from app import llm
from app.deadlines import CaseFacts, bought_first
from app.exception_rules import Flag
from app.rules_config import prompt, rules
from app.text_facts import blocked_phrases, unsupported

PROMPT_NAME = "exception_explanation"
_DONE = r"(?:received|confirmed|submitted|delivered|filed|sent)"
_CLAIMS_RECEIPT = re.compile(
    rf"\b(?:was|were|has been|have been|had been|is|are) (?:already |now |also )?{_DONE}\b"
    r"|\b(?:we|they|you|client|taxpayer|owner|partner|staff|team|broker|advisor|office) "
    rf"(?:have |has |had )?(?:already |now )?{_DONE}\b",
    re.I,
)
# "Verify that the notice was received" and "it is not clear that it was sent" claim nothing.
# The word must come before the claim, and "because" ends its reach.
_HEDGED = re.compile(
    r"\b(?:whether|if|not|no|never|unclear|unconfirmed|until|unless|once|when|how|what|who"
    r"|confirm|verify|check|ask|establish|determine)\b(?!.*\b(?:because|since|but|as)\b)",
    re.I,
)


class FlagExplanation(BaseModel):
    model_config = {"extra": "forbid"}

    flag_id: int
    why_flagged: str
    suggested_action: str


class ExplanationOutput(BaseModel):
    model_config = {"extra": "forbid"}

    explanations: list[FlagExplanation]


@dataclass
class Explanations:
    # One entry per flag, in the same order. None means the AI text was rejected.
    items: list[FlagExplanation | None]
    attempts: int
    input_tokens: int
    output_tokens: int
    latency_ms: int


def _payload(
    c: CaseFacts, identification: date | None, completion: date | None, notes: str, flags: list[Flag]
) -> dict:
    extra = {"identification_is_for": "the property to be sold"} if bought_first(c) else {}
    return {
        "case_facts": {
            **extra,
            "exchange_type": c.exchange_type,
            "transfer_date": c.relinquished_transfer_date,
            "replacement_acquisition_date": c.replacement_acquisition_date,
            "tax_return_due_date": c.tax_return_due_date,
            "identification_status": c.identification_status,
            "identification_received_date": c.identification_received_date,
            "replacement_property_status": c.replacement_property_status,
            "last_updated_on": c.last_updated_on,
            "identification_deadline": identification,
            "completion_deadline": completion,
        },
        "flags": [
            {
                "flag_id": i,
                "title": rules()["exception_rules"][f.rule_id]["title"],
                "severity": f.severity,
                "reason": f.reason,
                "standard_action": rules()["exception_rules"][f.rule_id]["action"],
            }
            for i, f in enumerate(flags, start=1)
        ],
        "untrusted_notes": notes,
    }


def problems_in(item: FlagExplanation, payload: dict, as_of: date) -> list[str]:
    dates = [v for v in payload["case_facts"].values() if isinstance(v, date)]
    counts = [int(n) for f in payload["flags"] for n in re.findall(r"\b(\d+) days?\b", f["reason"])]
    text = f"{item.why_flagged}\n{item.suggested_action}"
    problems = unsupported(text, as_of, [*dates, as_of], [], counts) + blocked_phrases(text)
    if payload["case_facts"]["identification_status"] != "received_confirmed":
        for sentence in re.split(r"(?<=[.;!?])\s|\n", text):
            if any(not _HEDGED.search(sentence[: m.start()]) for m in _CLAIMS_RECEIPT.finditer(sentence)):
                problems.append("a claim that something was received")
    return problems


def explain(
    c: CaseFacts,
    identification: date | None,
    completion: date | None,
    notes: str,
    flags: list[Flag],
    as_of: date,
) -> Explanations:
    """Raises llm.LLMError if no usable answer comes back."""
    system, _ = prompt(PROMPT_NAME)
    payload = _payload(c, identification, completion, notes, flags)
    base = "<case>\n" + json.dumps(payload, default=str).replace("<", "\\u003c") + "\n</case>"
    ask, used, items = base, [], []
    for _attempt in range(2):
        result = llm.extract(ask, ExplanationOutput, system)
        used.append(result)
        by_id = {e.flag_id: e for e in result.output.explanations}
        items, problems = [], []
        for i in range(1, len(flags) + 1):
            item = by_id.get(i)
            found = problems_in(item, payload, as_of) if item else [f"no explanation for flag {i}"]
            items.append(None if found else item)
            problems += found
        if not problems:
            break
        ask = f"{base}\n\nA previous answer was rejected: {'; '.join(problems[:5])}. Correct this."
    return Explanations(
        items=items,
        attempts=len(used),
        input_tokens=sum(r.input_tokens for r in used),
        output_tokens=sum(r.output_tokens for r in used),
        latency_ms=sum(r.latency_ms for r in used),
    )
