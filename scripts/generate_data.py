"""Build the synthetic evaluation set (`make data`). Deterministic: fixed seed and fixed "as of" date.

Narratives, cases and labels are authored in synthetic_enquiries.py and synthetic_cases.py. This script
fills slots, adds noise and writes data/dev, data/test and data/ground_truth.json. No LLM is involved.
The demo records shown in the app are separate: data/demo/seed.json.
"""

import json
import random
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import synthetic_cases as cases
import synthetic_enquiries as enquiries

SEED = 1031
AS_OF = date(2027, 1, 15)
TYPO_RATE = 0.3  # share of narratives that get typos
DATA = Path(__file__).resolve().parent.parent / "data"

LOCATIONS = {
    "dev": ["Boise, ID", "Tulsa, OK", "Spokane, WA", "Dayton, OH", "Mesa, AZ", "Mobile, AL", "Fresno, CA"],
    "test": ["Reno, NV", "Austin, TX", "Tampa, FL", "Omaha, NE", "Raleigh, NC", "Tacoma, WA", "Columbus, OH",
             "Aurora, CO", "Macon, GA", "Provo, UT", "Lansing, MI", "Savannah, GA"],
}
NAMES = ["Priya Nolan", "Owen Castillo", "Grace Whitlock", "Tomas Reyes", "Helen Marsh", "Andre Fulton",
         "Lena Osei", "Victor Hale", "Nadia Brandt", "Samuel Ortega"]
PARTNERS = {
    "title_escrow": "Harborline Title & Escrow",
    "broker": "Cedar Ridge Commercial",
    "cpa": "Ashford Tax Group",
    "attorney": "Lindqvist Law PLLC",
    "wealth_manager": "Northgate Wealth Partners",
}
OWNERS = ["J. Alvarez", "M. Chen", "R. Patel", "S. Brooks"]
NOTES = {
    "not_started": ["Intro call done.", "Exchange agreement signed, waiting on client.", ""],
    "in_progress": ["Client is touring properties.", "Client comparing two options.", "Left voicemail."],
    "submitted": ["Client sent identification form, not checked in.", "Form came by email, needs review."],
    "received_confirmed": ["Identification on file.", "Signed identification letter saved to file."],
    "not_applicable": ["Purchase already completed.", ""],
    "parked": ["Replacement parked, current property listed.", "Waiting on sale of current property."],
    "unknown": ["File transferred from another coordinator.", ""],
}
NEXT_STEP = {
    "not_identified": "Client to choose candidate properties",
    "identified": "Purchase contract signature",
    "under_contract": "Inspection period ends",
    "closing_scheduled": "Replacement property closing",
    "unknown": "Confirm property status with client",
}


def write_date(rng: random.Random, d: date) -> str:
    """A date as people type it. The year is dropped only for dates near AS_OF."""
    styles = [f"{d:%B} {d.day}, {d.year}", f"{d.month}/{d.day}/{d.year}"]
    if abs((d - AS_OF).days) <= 60:
        styles += [f"{d:%b} {d.day}", f"{d:%B} {d.day}"]
    return rng.choice(styles)


def write_value(rng: random.Random, value: int) -> str:
    millions = f"{value / 1_000_000:g}"
    return rng.choice([f"${value:,}", f"${millions}M", f"{millions} million", f"${millions}mm"])


def add_typos(rng: random.Random, text: str) -> str:
    """Swap two inner letters in up to three plain words. Slots and closing-timing phrases stay intact."""
    words = text.split(" ")
    protected = {"closing", "weeks", "three", "month", "early", "about", "reverse", "exchange"}
    candidates = [i for i, w in enumerate(words) if re.fullmatch(r"[a-z]{5,}", w) and w not in protected]
    for i in rng.sample(candidates, min(3, len(candidates))):
        w = words[i]
        k = rng.randint(1, len(w) - 3)
        words[i] = w[:k] + w[k + 1] + w[k] + w[k + 2:]
    return " ".join(words)


def build_enquiry(rng: random.Random, item: enquiries.Enquiry, location: str) -> tuple[dict, dict]:
    value = rng.randrange(*item.price_range, 50_000)
    closing = AS_OF + timedelta(days=item.close) if item.close is not None else None
    text = item.text
    if rng.random() < TYPO_RATE and not item.tags:
        text = add_typos(rng, text)

    facts = {
        "property_location": location if "{loc}" in item.text else None,
        "estimated_value": value if "{value}" in item.text else None,
        "expected_closing_date": closing.isoformat() if "{close}" in item.text else None,
        "closing_timing_text": item.timing,
        "transaction_stage": item.stage,
    }
    text = text.replace("{loc}", location).replace("{value}", write_value(rng, value))
    if closing:
        text = text.replace("{close}", write_date(rng, closing))

    gaps = [k for k in ("property_location", "estimated_value", "expected_closing_date") if facts[k] is None]
    if item.stage == "unknown":
        gaps.append("transaction_stage")
    if item.classification in (enquiries.GEN, enquiries.OTH):
        gaps.append("exchange_type")
    gaps += item.extra_gaps
    # A field with no single right answer cannot be scored as a gap either.
    skipped = {"exchange_type" if f == "classification" else f for f in item.unscored}
    gaps = [g for g in gaps if g not in skipped]

    name = rng.choice(NAMES)
    email = f"{name.split()[0].lower()}.{name.split()[1].lower()}@example.com"
    phone = f"555-01{rng.randint(0, 99):02d}"
    text = text.replace("{name}", name).replace("{email}", email).replace("{phone}", phone)
    received = datetime(AS_OF.year, AS_OF.month, AS_OF.day, tzinfo=timezone.utc) - timedelta(
        minutes=rng.randint(60, 2 * 24 * 60)
    )
    form_close = AS_OF + timedelta(days=item.form_close) if item.form_close is not None else None
    record = {
        "received_at": received.isoformat(),
        "source_channel": item.channel,
        "referral_partner_name": PARTNERS[item.role] if item.channel == "referral_partner" else None,
        "contact_name": name,
        "contact_email": email,
        "contact_phone": phone,
        "contact_role": item.role,
        "expected_closing_date": form_close.isoformat() if form_close else None,
        "free_text_notes": text,
    }
    truth = {
        "classification": item.classification,
        "needs_human_review": item.review,
        "facts": facts,
        "missing_information": gaps,
        "priority": item.priority,
        "unscored": item.unscored,
        "tags": item.tags,
    }
    return record, truth


def next_milestone(
    rng: random.Random, item: cases.Case, identification: str | None, completion: str | None
) -> tuple[str | None, str | None]:
    """A staff-entered next step on a weekday that never falls after the deadline it leads up to."""
    if item.property_status == "closed":
        if item.exchange_type != "reverse" or item.transfer:
            return None, None
        step = "Sale of relinquished property"
    else:
        step = NEXT_STEP[item.property_status]
    limit = identification if item.property_status == "not_identified" else completion
    last = AS_OF + timedelta(days=25)
    if limit and date.fromisoformat(limit) < AS_OF:
        step, last = "Confirm current status with client", AS_OF + timedelta(days=5)
    elif limit:
        last = min(last, date.fromisoformat(limit))
    days = [AS_OF + timedelta(days=n) for n in range((last - AS_OF).days + 1)]
    return step, rng.choice([d for d in days if d.weekday() < 5]).isoformat()


def build_case(rng: random.Random, item: cases.Case) -> tuple[dict, dict]:
    identification = completion = None
    if item.basis:
        identification, day_180 = cases.DEADLINES[item.transfer]
        completion = day_180 if item.basis == "180" else item.tax_due
    step, due = next_milestone(rng, item, identification, completion)
    owner = rng.choice(OWNERS) if item.has_owner else None
    updated_on = AS_OF - timedelta(days=item.updated_days_ago)
    updated = datetime(
        updated_on.year, updated_on.month, updated_on.day, rng.randint(14, 22), tzinfo=timezone.utc
    )
    tasks = [{"description": step, "owner": owner, "due_date": due, "status": "open"}] if step else []
    parked = item.exchange_type == "reverse" and item.property_status == "closed"
    notes_key = "parked" if parked else item.id_status
    record = {
        "exchange_type": item.exchange_type,
        "case_owner": owner,
        "relinquished_transfer_date": item.transfer,
        "replacement_acquisition_date": item.acquired,
        "tax_return_due_date": item.tax_due,
        "identification_status": item.id_status,
        "identification_received_date": item.received,
        "replacement_property_status": item.property_status,
        "next_expected_milestone": {"date": due, "text": step} if step else None,
        "open_tasks": tasks,
        "last_updated_at": updated.isoformat(),
        "notes": item.note or rng.choice(NOTES[notes_key]),
    }
    truth = {
        "scenario": item.scenario,
        "manual_review_required": item.basis is None,
        "identification_deadline": identification,
        "exchange_completion_deadline": completion,
        "flags": [{"rule_id": f[:5], "severity": cases.SEVERITY[f]} for f in item.flags],
    }
    return record, truth


def write_json(path: Path, content: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n")


def main() -> None:
    rng = random.Random(SEED)
    truth: dict = {"data_source": "SYNTHETIC", "as_of": AS_OF.isoformat(), "enquiries": {}, "cases": {}}
    sources = {"dev": (enquiries.DEV, cases.DEV), "test": (enquiries.TEST, cases.TEST)}

    for split, (enquiry_items, case_items) in sources.items():
        # Shuffle first so ids and order say nothing about the label.
        shuffled = rng.sample(enquiry_items, len(enquiry_items))
        places = LOCATIONS[split]
        rows = []
        for i, item in enumerate(shuffled, 1):
            record, answer = build_enquiry(rng, item, places[i % len(places)])
            key = f"ENQ-{split.upper()}-{i:03d}"
            rows.append({"enquiry_id": key, **record})
            truth["enquiries"][key] = answer
        write_json(DATA / split / "enquiries.json", rows)

        rows = []
        for i, item in enumerate(rng.sample(case_items, len(case_items)), 1):
            record, answer = build_case(rng, item)
            key = f"CASE-{split.upper()}-{i:03d}"
            rows.append({"case_id": key, **record})
            truth["cases"][key] = answer
        write_json(DATA / split / "cases.json", rows)
        print(f"{split}: {len(enquiry_items)} enquiries, {len(case_items)} cases")

    write_json(DATA / "ground_truth.json", truth)


if __name__ == "__main__":
    main()
