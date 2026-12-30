"""Exception rules EX-01 to EX-06. Plain code, no AI."""

from dataclasses import dataclass
from datetime import date

from app.deadlines import (
    CaseFacts,
    Conflict,
    bought_first,
    completed,
    date_conflicts,
    enabled_by_default,
    missing_dates,
)
from app.rules_config import Thresholds

SEVERITY_ORDER = ["critical", "action_required", "data_validation", "data_incomplete", "stale"]


@dataclass(frozen=True)
class Flag:
    rule_id: str
    severity: str
    reason: str
    # Same key = same problem. The wording of the reason changes daily; the key does not. The key holds the
    # dates involved, so a flag that staff resolved cannot hide a new one after the case dates change.
    key: str


def _days(n: int) -> str:
    return "1 day" if n == 1 else f"{n} days"


def _when(deadline: date, as_of: date) -> str:
    days = (deadline - as_of).days
    if days == 0:
        return f"is today ({deadline.isoformat()})"
    if days > 0:
        return f"is in {_days(days)} ({deadline.isoformat()})"
    return f"passed {_days(-days)} ago ({deadline.isoformat()})"


def _words(status: str | None) -> str:
    return (status or "not recorded").replace("_", " ")


def _data_conflicts(
    c: CaseFacts, identification: date | None, completion: date | None, as_of: date
) -> list[Conflict]:
    found = date_conflicts(c)
    received, status = c.identification_received_date, c.identification_status
    parked = bought_first(c)
    start = c.replacement_acquisition_date if parked else c.relinquished_transfer_date
    first_step = "replacement acquisition" if parked else "transfer"

    def add(code: str, text: str, *values) -> None:
        found.append(Conflict(code, text, values))

    if received:
        if start and received < start:
            add(
                "received_early",
                f"The identification received date is before the {first_step} date.",
                start,
                received,
            )
        if identification and received > identification:
            add(
                "received_late",
                "The identification received date is after the identification deadline.",
                identification,
                received,
            )
        if received > as_of:
            add("received_future", "The identification received date is in the future.", received)
        if status not in ("received_confirmed", "unknown", None):
            add(
                "received_status",
                f"An identification received date is entered, but the status is {_words(status)}.",
                status,
                received,
            )
    elif status == "received_confirmed":
        add("received_no_date", "Identification is marked as received, but no received date is entered.")
    if c.replacement_property_status == "closed":
        bought = c.replacement_acquisition_date
        if bought is None:
            add("closed_no_date", "The replacement is marked as closed, but no acquisition date is entered.")
        elif bought > as_of:
            add(
                "closed_future",
                "The replacement is marked as closed, but its acquisition date is in the future.",
                bought,
            )
        elif completion and bought > completion and not parked:
            add(
                "closed_late",
                "The replacement acquisition date is after the completion deadline.",
                completion,
                bought,
            )
    sold = c.relinquished_transfer_date
    if parked and completion and sold and sold > completion:
        add("sold_late", "The transfer date is after the completion deadline.", completion, sold)
    return found


def evaluate(
    c: CaseFacts,
    identification: date | None,
    completion: date | None,
    t: Thresholds,
    as_of: date,
    enabled: frozenset[str] | None = None,
) -> list[Flag]:
    """`identification` and `completion` are the dates in force: calculated, or overridden by staff."""
    flags: list[Flag] = []
    parked, done = bought_first(c), completed(c, as_of)
    enabled = enabled_by_default() if enabled is None else enabled

    # A second step finished inside the identification period needs no separate identification.
    last_step = c.relinquished_transfer_date if parked else c.replacement_acquisition_date
    done_early = done and identification is not None and last_step is not None and last_step <= identification
    if identification and c.identification_status != "received_confirmed" and not done_early:
        days = (identification - as_of).days
        reason = (
            f"The {'deadline to identify the property to be sold' if parked else 'identification deadline'} "
            f"{_when(identification, as_of)} and receipt is not confirmed "
            f"(status: {_words(c.identification_status)})."
        )
        if days < 0:
            flags.append(Flag("EX-02", "critical", reason, f"EX-02:{identification}"))
        elif days <= t.identification_warning_days:
            flags.append(Flag("EX-01", "action_required", reason, f"EX-01:{identification}"))

    if completion and not done:
        days = (completion - as_of).days
        if not parked:
            waiting = (
                "the replacement purchase is not marked as closed "
                f"(status: {_words(c.replacement_property_status)})"
            )
        elif c.relinquished_transfer_date and c.relinquished_transfer_date <= as_of:
            waiting = (
                "the improved property is not marked as closed "
                f"(status: {_words(c.replacement_property_status)})"
            )
        else:
            waiting = "the sale of the current property is not recorded"
        reason = f"The completion deadline {_when(completion, as_of)} and {waiting}."
        if days < 0:
            flags.append(Flag("EX-03", "critical", reason, f"EX-03:passed:{completion}"))
        elif days <= t.completion_warning_days:
            flags.append(Flag("EX-03", "action_required", reason, f"EX-03:upcoming:{completion}"))

    missing = []
    if not c.case_owner:
        missing.append("case owner")
    if c.exchange_type in (None, "unknown"):
        missing.append("exchange type")
    if c.identification_status in (None, "unknown"):
        missing.append("identification status")
    if c.replacement_property_status in (None, "unknown"):
        missing.append("replacement property status")
    missing += missing_dates(c, enabled)
    if missing:
        flags.append(
            Flag(
                "EX-04",
                "data_incomplete",
                f"Missing or unknown: {', '.join(missing)}.",
                "EX-04:" + ",".join(missing),
            )
        )

    if not done and c.last_updated_on:
        idle = (as_of - c.last_updated_on).days
        if idle >= t.stale_case_days:
            flags.append(
                Flag(
                    "EX-05",
                    "stale",
                    f"The case was last updated {_days(idle)} ago "
                    f"({c.last_updated_on.isoformat()}) and is still open.",
                    # Raised again after each further stale period, even if staff resolved the last one.
                    f"EX-05:{c.last_updated_on}:{idle // t.stale_case_days}",
                )
            )

    conflicts = _data_conflicts(c, identification, completion, as_of)
    if conflicts:
        flags.append(
            Flag(
                "EX-06",
                "data_validation",
                " ".join(x.text for x in conflicts),
                "EX-06:" + ",".join(x.key for x in conflicts),
            )
        )
    return flags
