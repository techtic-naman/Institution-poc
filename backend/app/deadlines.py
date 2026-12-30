"""Deadline calculation. Plain date arithmetic, no AI.

Deferred exchanges are always calculated. Rules for reverse and improvement exchanges are proposals that the
client has not approved, so they are used only when switched on; otherwise those cases need manual review.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from app.rules_config import rules


@dataclass(frozen=True)
class CaseFacts:
    exchange_type: str | None = None
    case_owner: str | None = None
    relinquished_transfer_date: date | None = None
    replacement_acquisition_date: date | None = None
    tax_return_due_date: date | None = None
    identification_status: str | None = None
    identification_received_date: date | None = None
    replacement_property_status: str | None = None
    last_updated_on: date | None = None


@dataclass(frozen=True)
class Deadlines:
    identification: date | None
    completion: date | None
    rule_version: str
    basis: str
    shortened: bool = False

    @property
    def manual_review_required(self) -> bool:
        return self.identification is None


@dataclass(frozen=True)
class Conflict:
    code: str
    text: str
    # What the conflict is about. A new value makes it a new problem, even if staff resolved the last one.
    values: tuple = ()

    @property
    def key(self) -> str:
        return "/".join([self.code, *(str(v) for v in self.values)])


def date_conflicts(c: CaseFacts) -> list[Conflict]:
    """Date orders that cannot be right for the exchange type."""
    transfer, bought, tax = (
        c.relinquished_transfer_date,
        c.replacement_acquisition_date,
        c.tax_return_due_date,
    )
    found = []
    if transfer and tax and tax < transfer:
        found.append(
            Conflict("tax_early", "The tax return due date is before the transfer date.", (transfer, tax))
        )
    if transfer and bought:
        if c.exchange_type == "deferred" and bought < transfer:
            found.append(
                Conflict(
                    "bought_first",
                    "The replacement was acquired before the transfer, "
                    "which does not match a deferred exchange.",
                    (transfer, bought),
                )
            )
        if c.exchange_type == "reverse" and bought > transfer:
            found.append(
                Conflict(
                    "sold_first",
                    "The replacement was acquired after the transfer, "
                    "which does not match a reverse exchange.",
                    (transfer, bought),
                )
            )
    return found


def bought_first(c: CaseFacts) -> bool:
    """True if a titleholder takes the new property before the old one is sold.

    The deadlines then run from that purchase, and the exchange ends with the sale.
    """
    transfer, bought = c.relinquished_transfer_date, c.replacement_acquisition_date
    if c.exchange_type == "reverse":
        return True
    return c.exchange_type == "improvement" and bought is not None and (transfer is None or bought < transfer)


def completed(c: CaseFacts, as_of: date) -> bool:
    """True if the case records the last step of the exchange."""
    closed = c.replacement_property_status == "closed"
    if not bought_first(c):
        return closed
    sold = c.relinquished_transfer_date is not None and c.relinquished_transfer_date <= as_of
    return sold and (closed or c.exchange_type == "reverse")


def enabled_by_default() -> frozenset[str]:
    return frozenset(k for k, v in rules()["proposed_date_rules"].items() if v["enabled"])


def missing_dates(c: CaseFacts, enabled: frozenset[str]) -> list[str]:
    """The dates that a calculation needs and the case does not have."""
    transfer, bought, tax = (
        c.relinquished_transfer_date,
        c.replacement_acquisition_date,
        c.tax_return_due_date,
    )
    if c.exchange_type != "deferred" and c.exchange_type not in enabled:
        return []
    found = []
    if c.exchange_type == "reverse" and bought is None:
        found.append("replacement acquisition date")
    elif c.exchange_type == "improvement" and bought is None and transfer is None:
        found.append("transfer date or replacement acquisition date")
    elif c.exchange_type == "deferred" and transfer is None:
        found.append("transfer date")
    # The tax date counts from the year of the sale, so it is needed only once the sale is entered.
    if tax is None and (transfer or c.exchange_type == "deferred"):
        found.append("tax return due date")
    return found


def calculate(c: CaseFacts, enabled: frozenset[str] | None = None) -> Deadlines:
    """`enabled` lists the proposed rules that are switched on. By default, what config/rules.yaml says."""
    cfg = rules()
    enabled = enabled_by_default() if enabled is None else enabled
    kind = c.exchange_type
    version = cfg["proposed_date_rules"][kind]["version"] if kind in enabled else cfg["deadline_rule_version"]

    def manual(reason: str) -> Deadlines:
        return Deadlines(None, None, version, f"Manual review required. {reason}")

    if kind in (None, "unknown"):
        return manual("The exchange type is not known.")
    if kind != "deferred" and kind not in enabled:
        return manual(f"No approved date rules exist for {kind} exchanges.")
    missing = missing_dates(c, enabled)
    if missing:
        return manual(f"Missing: {' and '.join(missing)}.")
    conflicts = date_conflicts(c)
    if conflicts:
        return manual(conflicts[0].text)

    id_days, exchange_days = cfg["deferred"]["identification_days"], cfg["deferred"]["exchange_days"]
    parked, tax = bought_first(c), c.tax_return_due_date
    start = c.replacement_acquisition_date if parked else c.relinquished_transfer_date
    anchor = "replacement acquisition date" if parked else "transfer date"
    full_period = start + timedelta(days=exchange_days)
    # Before the sale is entered, there is no tax year to take a due date from.
    shortened = bool(c.relinquished_transfer_date and tax and tax < full_period)
    subject = " of the property to be sold" if parked else ""
    basis = f"Identification{subject}: {anchor} + {id_days} days. Completion: "
    if shortened:
        basis += (
            "the tax return due date, because it is earlier than "
            f"{anchor} + {exchange_days} days ({full_period.isoformat()})."
        )
    elif parked and not c.relinquished_transfer_date:
        basis += f"{anchor} + {exchange_days} days. Check again when the sale date is entered."
    else:
        basis += f"{anchor} + {exchange_days} days, which is not later than the tax return due date."
    if kind == "improvement":
        basis += " The planned work must be finished, and the property received, by the completion date."
    return Deadlines(
        identification=start + timedelta(days=id_days),
        completion=min(full_period, tax) if shortened else full_period,
        rule_version=version,
        basis=basis,
        shortened=shortened,
    )
