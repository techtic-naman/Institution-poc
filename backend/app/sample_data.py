"""Builds the "Download test data" ZIP: the made-up records behind the demo and the scores, as CSV files."""

import csv
import io
import json
import zipfile
from datetime import date
from pathlib import Path

from app.csv_import import CASE_COLUMNS, ENQUIRY_COLUMNS
from app.seed import build_case, build_enquiry, seed_data

DATA = Path(__file__).resolve().parents[2] / "data"
EXPECTED_ENQUIRY = [
    "file_row",
    "enquiry_id",
    "type",
    "needs_human_review",
    "priority",
    "property_location",
    "estimated_value",
    "expected_closing_date",
    "closing_timing_text",
    "transaction_stage",
    "missing_information",
]
EXPECTED_CASE = [
    "file_row",
    "case_id",
    "scenario",
    "manual_review_required",
    "identification_deadline",
    "completion_deadline",
    "exceptions",
]

README = """TEST DATA - INSTITUTIONAL 1031 PoC
Every person, company, enquiry and case here is made up. No real client data.

demo/  The {demo_enquiries} enquiries and {demo_cases} cases the app starts with.
       Their dates move with today's date.
test/  The {test_enquiries} enquiries and {test_cases} cases used to score the app, with the expected answers.

You can load enquiries.csv and cases.csv with "Import from CSV" on the Enquiries and Exchange cases pages.
In the expected files, file_row is the row number of the same record in enquiries.csv or cases.csv.

When you compare the app with the expected answers:
- The answers assume that today is {as_of}. On another day, priorities and exceptions can differ,
  and so can dates written without a year.
- Imported records count as received and updated today, so "No recent update" (EX-05) will not appear.
- The deadline rules are illustrative and have not been approved by a tax professional.
"""


def _csv(columns: list[str], rows: list[dict]) -> bytes:
    out = io.StringIO()
    writer = csv.DictWriter(out, columns, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode("utf-8-sig")  # the mark makes Excel read it as UTF-8


def _load(name: str):
    return json.loads((DATA / name).read_text())


def _expected_enquiry(row: int, enquiry_id: str, truth: dict) -> dict:
    return {
        "file_row": row,
        "enquiry_id": enquiry_id,
        "type": truth["classification"],
        "needs_human_review": {True: "yes", False: "no"}.get(truth["needs_human_review"], "either"),
        "priority": truth["priority"],
        **truth["facts"],
        "missing_information": ", ".join(truth["missing_information"]),
    }


def _expected_case(row: int, case_id: str, truth: dict) -> dict:
    return {
        "file_row": row,
        "case_id": case_id,
        "scenario": truth["scenario"],
        "manual_review_required": "yes" if truth["manual_review_required"] else "no",
        "identification_deadline": truth["identification_deadline"],
        "completion_deadline": truth["exchange_completion_deadline"],
        "exceptions": ", ".join(f"{f['rule_id']} {f['severity']}" for f in truth["flags"]),
    }


def build_zip(today: date) -> bytes:
    seed, truth = seed_data(), _load("ground_truth.json")
    enquiries, cases = _load("test/enquiries.json"), _load("test/cases.json")
    files = {
        "README.txt": README.format(
            demo_enquiries=len(seed["enquiries"]),
            demo_cases=len(seed["cases"]),
            test_enquiries=len(enquiries),
            test_cases=len(cases),
            as_of=truth["as_of"],
        ).encode(),
        "demo/enquiries.csv": _csv(
            ENQUIRY_COLUMNS, [vars(build_enquiry(r, today)) for r in seed["enquiries"]]
        ),
        "demo/cases.csv": _csv(CASE_COLUMNS, [vars(build_case(r, today)) for r in seed["cases"]]),
        "test/enquiries.csv": _csv(
            ENQUIRY_COLUMNS, [{**e, "narrative": e["free_text_notes"]} for e in enquiries]
        ),
        "test/enquiries_expected.csv": _csv(
            EXPECTED_ENQUIRY,
            [
                _expected_enquiry(n, e["enquiry_id"], truth["enquiries"][e["enquiry_id"]])
                for n, e in enumerate(enquiries, start=2)
            ],
        ),
        "test/cases.csv": _csv(CASE_COLUMNS, cases),
        "test/cases_expected.csv": _csv(
            EXPECTED_CASE,
            [
                _expected_case(n, c["case_id"], truth["cases"][c["case_id"]])
                for n, c in enumerate(cases, start=2)
            ],
        ),
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in files.items():
            z.writestr(f"test-data/{name}", content)
    return out.getvalue()
