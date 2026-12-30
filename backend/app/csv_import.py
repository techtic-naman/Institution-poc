"""CSV import: checks the columns, then each row. Good rows are kept, bad rows are reported."""

import csv
import io
from typing import TypeVar

from fastapi import HTTPException, UploadFile
from pydantic import BaseModel, ValidationError

M = TypeVar("M", bound=BaseModel)

MAX_BYTES = 1_000_000
MAX_ROWS = 500

ENQUIRY_COLUMNS = [
    "source_channel",
    "narrative",
    "referral_partner_name",
    "contact_name",
    "contact_email",
    "contact_phone",
    "contact_role",
    "exchange_type",
    "property_location",
    "estimated_value",
    "currency",
    "expected_closing_date",
    "transaction_stage",
]
CASE_COLUMNS = [
    "exchange_type",
    "case_owner",
    "relinquished_transfer_date",
    "replacement_acquisition_date",
    "tax_return_due_date",
    "identification_status",
    "identification_received_date",
    "replacement_property_status",
    "notes",
]
REQUIRED = {"enquiries": ["source_channel", "narrative"], "cases": ["exchange_type"]}

EXAMPLES = {
    "enquiries": [
        "email",
        "Selling a small office in Mesa, AZ. Contract is signed. We plan to buy again after the sale.",
        "Cedar Ridge Commercial",
        "Sample Person",
        "sample.person@example.com",
        "555-0100",
        "broker",
        "",
        "Mesa, AZ",
        "1200000",
        "USD",
        "2027-03-15",
        "under_contract",
    ],
    "cases": [
        "deferred",
        "M. Chen",
        "2027-01-04",
        "",
        "2028-04-17",
        "in_progress",
        "",
        "not_identified",
        "Sample case for import.",
    ],
}


def template(kind: str) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(ENQUIRY_COLUMNS if kind == "enquiries" else CASE_COLUMNS)
    writer.writerow(EXAMPLES[kind])
    return out.getvalue()


def parse(file: UploadFile, kind: str, schema: type[M]) -> tuple[list[M], list[dict]]:
    """Return valid rows and a list of {row, errors}. Row 1 is the header, as in a spreadsheet."""
    raw = file.file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "The file is larger than 1 MB.")
    try:
        records = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True))
        header = [h.strip() for h in records[0]] if records else []
        # Blank rows are skipped but still counted, so the numbers match the spreadsheet.
        rows = [(number, r) for number, r in enumerate(records[1:], start=2) if any(v.strip() for v in r)]
    except (UnicodeDecodeError, csv.Error) as exc:
        raise HTTPException(422, "This is not a readable CSV file. Save it as CSV with UTF-8 text.") from exc

    allowed = ENQUIRY_COLUMNS if kind == "enquiries" else CASE_COLUMNS
    missing = [c for c in REQUIRED[kind] if c not in header]
    unknown = [h or "(blank)" for h in header if h not in allowed]
    if missing or unknown or len(set(header)) != len(header):
        parts = [f"missing columns: {', '.join(missing)}"] if missing else []
        parts += [f"unknown columns: {', '.join(unknown)}"] if unknown else []
        parts += ["a column appears twice"] if len(set(header)) != len(header) else []
        raise HTTPException(422, f"The columns do not match the template ({'; '.join(parts)}).")
    if len(rows) > MAX_ROWS:
        raise HTTPException(422, f"The file has more than {MAX_ROWS} rows.")

    good, rejected = [], []
    for number, row in rows:
        if len(row) != len(header):
            rejected.append({"row": number, "errors": ["The number of values does not match the header."]})
            continue
        values = {k: v.strip() for k, v in zip(header, row, strict=True) if v.strip()}
        try:
            good.append(schema(**values))
        except ValidationError as exc:
            errors = [f"{e['loc'][0] if e['loc'] else 'row'}: {e['msg']}" for e in exc.errors()]
            rejected.append({"row": number, "errors": errors})
    return good, rejected
