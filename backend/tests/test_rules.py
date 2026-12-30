import json
from datetime import date
from pathlib import Path

import pytest

from app.deadlines import CaseFacts, calculate
from app.exception_rules import evaluate
from app.rules_config import default_thresholds
from app.text_facts import (
    amount,
    blocked_phrases,
    exact_date,
    find_amounts,
    find_dates,
    quoted_in,
    unsupported,
)
from app.triage import _located, missing_information, priority, unread_dates

VECTORS = json.loads((Path(__file__).resolve().parents[2] / "eval" / "date_vectors.json").read_text())[
    "vectors"
]
TODAY = date(2027, 1, 15)
T = default_thresholds()


@pytest.mark.parametrize("v", VECTORS, ids=lambda v: v["case"])
def test_deadlines_match_independent_dates(v):
    got = calculate(
        CaseFacts(
            exchange_type="deferred",
            relinquished_transfer_date=date.fromisoformat(v["transfer"]),
            tax_return_due_date=date.fromisoformat(v["tax_due"]),
        )
    )
    assert got.identification.isoformat() == v["identification"]
    assert got.completion.isoformat() == v["completion"]


@pytest.mark.parametrize(
    "facts",
    [
        {"exchange_type": "reverse"},
        {"exchange_type": "improvement"},
        {"exchange_type": "unknown"},
        {"exchange_type": None},
        {"exchange_type": "deferred", "relinquished_transfer_date": None},
        {"exchange_type": "deferred", "tax_return_due_date": None},
        {"exchange_type": "deferred", "tax_return_due_date": date(2026, 1, 1)},
        {"exchange_type": "deferred", "replacement_acquisition_date": date(2026, 1, 1)},
    ],
)
def test_unsupported_cases_get_no_date(facts):
    base = {"relinquished_transfer_date": date(2026, 12, 1), "tax_return_due_date": date(2027, 10, 15)}
    got = calculate(CaseFacts(**{**base, **facts}))
    assert got.manual_review_required
    assert got.identification is None and got.completion is None
    assert got.basis.startswith("Manual review required")


def case(**changes) -> CaseFacts:
    base = dict(
        exchange_type="deferred",
        case_owner="A. Person",
        relinquished_transfer_date=date(2026, 12, 20),
        tax_return_due_date=date(2027, 10, 15),
        identification_status="in_progress",
        replacement_property_status="not_identified",
        last_updated_on=TODAY,
    )
    return CaseFacts(**{**base, **changes})


def fired(c, identification=date(2027, 3, 1), completion=date(2027, 7, 1)):
    return [(f.rule_id, f.severity) for f in evaluate(c, identification, completion, T, TODAY)]


@pytest.mark.parametrize(
    "deadline, expected",
    [
        (date(2027, 1, 26), []),
        (date(2027, 1, 25), [("EX-01", "action_required")]),
        (date(2027, 1, 15), [("EX-01", "action_required")]),
        (date(2027, 1, 14), [("EX-02", "critical")]),
    ],
)
def test_identification_boundaries(deadline, expected):
    assert fired(case(), identification=deadline) == expected


@pytest.mark.parametrize(
    "deadline, expected",
    [
        (date(2027, 2, 15), []),
        (date(2027, 2, 14), [("EX-03", "action_required")]),
        (date(2027, 1, 15), [("EX-03", "action_required")]),
        (date(2027, 1, 14), [("EX-03", "critical")]),
    ],
)
def test_completion_boundaries(deadline, expected):
    assert fired(case(), completion=deadline) == expected


def test_stale_boundary():
    assert fired(case(last_updated_on=date(2027, 1, 2))) == []
    assert fired(case(last_updated_on=date(2027, 1, 1))) == [("EX-05", "stale")]


def test_missing_and_conflicting_data():
    assert ("EX-04", "data_incomplete") in fired(case(case_owner=None))
    early = case(identification_status="received_confirmed", identification_received_date=date(2026, 12, 1))
    assert fired(early) == [("EX-06", "data_validation")]


def test_confirmed_or_early_purchase_silences_identification():
    ok = case(identification_status="received_confirmed", identification_received_date=date(2027, 1, 5))
    assert fired(ok, identification=date(2027, 1, 16)) == []
    bought = case(replacement_property_status="closed", replacement_acquisition_date=date(2027, 1, 10))
    assert fired(bought, identification=date(2027, 1, 16)) == []


@pytest.mark.parametrize(
    "text, expected",
    [
        ("February 3", date(2027, 2, 3)),
        ("closing on Feb. 3rd", date(2027, 2, 3)),
        ("1/21/2027", date(2027, 1, 21)),
        ("3 February 2027", date(2027, 2, 3)),
        ("January 14", date(2027, 1, 14)),
        ("November 30", date(2026, 11, 30)),
        ("October 1", date(2027, 10, 1)),
        ("no later than February 3", date(2027, 2, 3)),
        ("two weeks after February 3", None),
        ("no earlier than February 3", None),
        ("between February 3 and 5", None),
        ("around February 3", None),
        ("early next month", None),
        ("February 30", None),
        ("Feb 3 or Feb 9", None),
        ("next week, on February 3", date(2027, 2, 3)),
        ("in 5 days, January 20", date(2027, 1, 20)),
        ("30-day escrow closing January 20, 2027", date(2027, 1, 20)),
        ("no sooner than February 3", None),
        ("not before February 3", None),
        ("past February 3", None),
        ("two days before February 3", None),
        ("30 days from January 20", None),
        ("January 20-22", None),
        ("January 20 or 21", None),
        ("January 8 to 30", None),
        ("20th to 22nd of January", None),
        ("1/20-22", None),
        ("1/2 or 1/3", None),
        ("1/28", date(2027, 1, 28)),
        ("2/3", date(2027, 2, 3)),
        ("closing on our 1/2 interest January 20", date(2027, 1, 20)),
    ],
)
def test_exact_date(text, expected):
    assert exact_date(text, TODAY) == expected


def test_past_date_without_year():
    assert exact_date("December 20", TODAY, past=True) == date(2026, 12, 20)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("$5.3mm", 5_300_000), ("4.15 million", 4_150_000), ("$875,000", 875_000), ("$1.9M", 1_900_000),
        ("900k", 900_000), ("5,300,000", 5_300_000), ("a lot", None), ("$1M to $2M", None),
    ],
)  # fmt: skip
def test_amount(text, expected):
    assert amount(text) == expected


def test_amounts_with_the_currency_after_them():
    assert find_amounts("3,000,000 dollars, or 2,000,000 USD, or 4 million dollars") == [
        3_000_000,
        2_000_000,
        4_000_000,
    ]


def test_distances_and_areas_are_not_amounts():
    assert find_amounts("5 miles away, 20,000 sq ft, a 1031 exchange, 12 units") == []


def test_unsupported_text_is_caught():
    known = [date(2027, 2, 3)]
    assert unsupported("Closing February 3 or 2027-02-03 for $2M", TODAY, known, [2_000_000]) == []
    assert unsupported("Closing March 9 for $3M, 45 days", TODAY, known, [2_000_000], [2]) == [
        "date: March 9", "amount: 3000000", "day count: 45",
    ]  # fmt: skip
    assert blocked_phrases("Every exchange is guaranteed to be tax free.")
    assert not blocked_phrases("Your own advisor can help with tax questions.")
    assert quoted_in("we\u2019re selling", "Hi,  we're  Selling now")


def facts(**changes):
    base = dict(
        property_location="Mesa, AZ", estimated_value=1, expected_closing_date="2027-01-29",
        transaction_stage="closing_scheduled",
    )  # fmt: skip
    return {**base, **changes}


@pytest.mark.parametrize(
    "changes, expected",
    [
        ({}, "priority_review"),
        ({"estimated_value": None}, "urgent_review"),
        ({"estimated_value": None, "expected_closing_date": "2027-01-15"}, "urgent_review"),
        ({"estimated_value": None, "expected_closing_date": "2027-01-30"}, "standard_review"),
        ({"expected_closing_date": "2027-01-08", "transaction_stage": "sold"}, "priority_review"),
        ({"expected_closing_date": None, "closing_timing_text": "next week"}, "priority_review"),
        ({"expected_closing_date": None}, "standard_review"),
    ],
)
def test_priority(changes, expected):
    f = facts(**changes)
    label, reasons = priority(f, missing_information("deferred_exchange", f), T, TODAY)
    assert label == expected
    assert reasons


def test_closing_after_the_deadline_is_flagged():
    late = case(
        identification_status="received_confirmed",
        identification_received_date=date(2027, 1, 5),
        replacement_property_status="closed",
        replacement_acquisition_date=date(2027, 1, 10),
    )
    assert fired(late, completion=date(2027, 1, 9)) == [("EX-06", "data_validation")]
    assert fired(late, completion=date(2027, 1, 10)) == []


def test_near_date_that_was_not_read_as_closing_raises_priority():
    text = "The owner gave us until January 27, 2027 to finish. We might list ours in March 2028."
    unread = unread_dates(text, None, TODAY)
    assert unread == [date(2027, 1, 27)]
    f = facts(expected_closing_date=None)
    assert priority(f, ["expected_closing_date"], T, TODAY)[0] == "standard_review"
    assert priority(f, ["expected_closing_date"], T, TODAY, unread)[0] == "priority_review"
    assert unread_dates(text, "2027-01-27", TODAY) == []
    fractions = "A 1/20 acre lot, a 1/25 interest, 1/22 of the shares and a 5/1 ARM loan."
    assert unread_dates(fractions, None, TODAY) == []
    both = [date(2027, 1, 20), date(2027, 1, 22)]
    assert unread_dates("It closes 1/20, or 1/22/2027.", None, TODAY) == both


@pytest.mark.parametrize(
    "answer, text, expected",
    [
        ("Mesa, AZ", "a shop in Mesa, AZ", "Mesa, AZ"),
        ("Mesa, AZ", "a shop in mesa az", "Mesa, AZ"),
        ("Nashville, TN", "a Nashville office in Tennessee", "Nashville, TN"),
        ("Portland, OR", "a shop in Portland", "Portland"),
        ("Reno, NV", "we will renovate it", None),
        ("Portland, OR", "a shop in Portland or Salem", "Portland"),
        ("Portland, OR", "a shop in Portland, or maybe Salem", "Portland"),
        ("Portland, OR", "a shop in portland, or.", "Portland, OR"),
        ("Portland, OR", "SELLING A SHOP IN PORTLAND OR SALEM", "Portland"),
        ("Columbus, IN", "Columbus in good condition", "Columbus"),
        ("Tulsa, OK", "OK so we sell in Tulsa", "Tulsa"),
        ("Tulsa, OK", "a shop in Tulsa, OK for $1M", "Tulsa, OK"),
        ("Kansas City, KS", "an office in Kansas City", "Kansas City"),
        ("Kansas City, KS", "an office in Kansas City, Kansas", "Kansas City, KS"),
        ("Charleston, VA", "a shop in Charleston, West Virginia", "Charleston"),
        ("New York, NY", "an office in New York", "New York, NY"),
        ("Phoenix, AZ", "a shop in Pheonix, AZ", "Phoenix, AZ"),
        ("St. Louis, MO", "a shop in St Louis, MO", "St. Louis, MO"),
        ("Washington, DC", "an office in Washington, D.C. for $2M", "Washington, DC"),
        ("Mesa, AZ", "a shop in Mesa, Ariz.", "Mesa, AZ"),
        ("Mesa, AZ (near Phoenix", "a shop in Mesa", "Mesa"),
    ],
)
def test_location_keeps_only_what_the_text_says(answer, text, expected):
    found = _located(answer, text)
    assert (found[0] if found else None) == expected


@pytest.mark.parametrize(
    "text",
    [
        "This property qualifies for a 1031.",
        "You will owe no tax on the sale.",
        "It is confirmed eligible.",
        "This property will qualify for a 1031 exchange.",
        "Your sale will qualify for full tax deferral.",
        "You can defer all capital gains tax.",
        "You won't owe any tax.",
        "You won\u2019t owe any tax.",
        "This is a valid 1031 exchange.",
        "The case is in compliance.",
        "Tell us whether you are free, because your sale qualifies.",
    ],
)
def test_eligibility_and_tax_claims_are_blocked(text):
    assert blocked_phrases(text)


@pytest.mark.parametrize(
    "text",
    [
        "Confirm whether the property qualifies for an exchange with their advisor.",
        "We cannot say whether the client is eligible.",
        "Does your sale qualify?",
        "Your own advisor should cover tax and legal questions.",
    ],
)
def test_questions_about_eligibility_are_allowed(text):
    assert not blocked_phrases(text)


@pytest.mark.parametrize(
    "text",
    [
        "We own a 1/3 undivided interest in an office building.",
        "I am a 1/3 owner of a duplex, 1/2 down.",
        "A 1/4 section of farmland, 1/2 an acre lot.",
        "It is a 3/2 house with a 7/1 adjustable loan.",
        "Units 11 and 12 may be sold later.",
    ],
)
def test_fractions_and_the_verb_may_are_not_dates(text):
    assert find_dates(text, TODAY) == []


def test_short_dates_are_still_read():
    text = "Closing on 2/3. The other sale closes 1/20, and recording is due 12 May 2027."
    assert find_dates(text, TODAY) == [date(2027, 2, 3), date(2027, 1, 20), date(2027, 5, 12)]


def test_received_date_in_the_future_is_flagged():
    c = case(identification_status="received_confirmed", identification_received_date=date(2027, 1, 16))
    assert fired(c, identification=date(2027, 1, 17)) == [("EX-06", "data_validation")]


# --- Proposed rules for reverse and improvement exchanges ---
# The expected dates come from GNU date, not from the application.

BOTH = frozenset({"reverse", "improvement"})


def proposed(kind, transfer=None, bought=None, tax=None, **changes) -> CaseFacts:
    def day(text):
        return date.fromisoformat(text) if text else None

    return case(
        exchange_type=kind,
        relinquished_transfer_date=day(transfer),
        replacement_acquisition_date=day(bought),
        tax_return_due_date=day(tax),
        **changes,
    )


@pytest.mark.parametrize(
    "kind, transfer, bought, tax, identification, completion, shortened",
    [
        # Reverse: both periods run from the purchase.
        ("reverse", None, "2024-01-15", None, "2024-02-29", "2024-07-13", False),
        ("reverse", None, "2026-12-05", None, "2027-01-19", "2027-06-03", False),
        # After the sale, the tax return due date of that year can end the exchange sooner.
        ("reverse", "2026-12-20", "2026-12-05", "2027-04-15", "2027-01-19", "2027-04-15", True),
        ("reverse", "2027-01-10", "2026-12-05", "2028-04-17", "2027-01-19", "2027-06-03", False),
        # Improvement, old property sold first: as in a deferred exchange.
        ("improvement", "2026-10-18", None, "2027-04-15", "2026-12-02", "2027-04-15", True),
        ("improvement", "2026-10-17", "2026-11-30", "2027-04-15", "2026-12-01", "2027-04-15", False),
        # Improvement, new property bought first: as in a reverse exchange.
        ("improvement", None, "2026-08-31", None, "2026-10-15", "2027-02-27", False),
        ("improvement", "2027-02-28", "2026-11-30", "2028-04-17", "2027-01-14", "2027-05-29", False),
    ],
)
def test_proposed_rules_match_independent_dates(
    kind, transfer, bought, tax, identification, completion, shortened
):
    c = proposed(kind, transfer, bought, tax)
    got = calculate(c, BOTH)
    assert (str(got.identification), str(got.completion)) == (identification, completion)
    assert got.shortened == shortened and got.rule_version == f"{kind}-v1-proposed"
    # Switched off, which is how the app is delivered, there is no date.
    for enabled in (frozenset(), None, BOTH - {kind}):
        off = calculate(c, enabled)
        assert off.manual_review_required and off.completion is None


@pytest.mark.parametrize(
    "facts, words",
    [
        (("reverse",), "replacement acquisition date"),
        (("reverse", "2026-12-20", "2026-12-05"), "tax return due date"),
        (("reverse", "2026-12-01", "2026-12-05", "2027-04-15"), "after the transfer"),
        (("improvement",), "transfer date or replacement acquisition date"),
        (("improvement", "2026-12-20"), "tax return due date"),
    ],
)
def test_proposed_rules_ask_for_review_when_dates_are_missing_or_wrong(facts, words):
    got = calculate(proposed(*facts), BOTH)
    assert got.manual_review_required and words in got.basis


def proposed_flags(c) -> list[tuple[str, str]]:
    d = calculate(c, BOTH)
    return [
        (f.rule_id, f.severity, f.reason) for f in evaluate(c, d.identification, d.completion, T, TODAY, BOTH)
    ]


def test_reverse_case_waits_for_the_sale_not_the_purchase():
    # Bought 43 days ago, so the property to be sold must be identified in 2 days.
    [flag] = proposed_flags(proposed("reverse", bought="2026-12-03", replacement_property_status="closed"))
    assert flag[:2] == ("EX-01", "action_required") and "property to be sold" in flag[2]
    received = dict(
        identification_status="received_confirmed",
        identification_received_date=date(2026, 9, 1),
        replacement_property_status="closed",
    )
    # Bought 160 days ago and the sale is still open, although the purchase is closed.
    [flag] = proposed_flags(proposed("reverse", bought="2026-08-08", **received))
    assert flag[:2] == ("EX-03", "action_required") and "sale of the current property" in flag[2]
    sold = proposed("reverse", "2027-01-10", "2026-08-08", "2028-04-17", **received)
    assert proposed_flags(sold) == []
    late = proposed("reverse", "2027-01-10", "2026-07-01", "2028-04-17", **received)
    assert [f[0] for f in proposed_flags(late)] == ["EX-06"]


def test_improvement_after_a_purchase_needs_both_steps():
    received = dict(identification_status="received_confirmed", identification_received_date=date(2026, 9, 1))
    c = proposed("improvement", "2027-01-10", "2026-08-08", "2028-04-17", **received)
    [flag] = proposed_flags(c)
    assert flag[0] == "EX-03" and "improved property" in flag[2]
