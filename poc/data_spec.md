# Data Spec

_poc-builder Step 2. All data is SYNTHETIC. Rules and thresholds below are illustrative until the client approves them._

## Datasets
| Set | File | Size | Use |
|-----|------|------|-----|
| Demo | `data/demo/seed.json` (in git) | 12 enquiries, 15 cases, 5 partners, 4 email examples | Shown in the app |
| Dev | `data/dev/` | 14 enquiries, 17 cases | Tuning prompts |
| Test | `data/test/` | 36 enquiries, 46 cases | Scoring only; never tuned on |
| Date vectors | `eval/date_vectors.json` (in git) | 13 | Deadline engine tests: leap years, month ends, shortened periods |

Checkpoint 2: the project lead told us to continue on 30 December 2026. No 1031 practitioner has reviewed the samples yet.

The SOW asks for 8 to 12 enquiries and 10 to 15 cases. The demo set matches that; dev and test exist for scoring.
With 36 test enquiries, one mistake moves classification accuracy by about 3 points, so scores are indicative only. Only 7 test
enquiries must be escalated to human review, so that 90% target means 7 of 7.

## Schema
**Enquiry:** `enquiry_id`, `received_at`, `source_channel`, `referral_partner_name`, `contact_name`,
`contact_email`, `contact_phone`, `contact_role`, `expected_closing_date` (typed in the form, usually blank),
`free_text_notes`. Other optional form fields from the SOW are left blank so facts must come from the narrative.

**Case:** `case_id`, `exchange_type`, `case_owner`, `relinquished_transfer_date`, `replacement_acquisition_date`,
`tax_return_due_date`, `identification_status`, `identification_received_date`, `replacement_property_status`,
`next_expected_milestone`, `open_tasks`, `last_updated_at`, `notes`.

| Field | Values |
|-------|--------|
| classification | deferred_exchange, reverse_exchange, improvement_exchange, general_consultation, other_unclear |
| priority | urgent_review, priority_review, standard_review |
| transaction_stage | exploring, under_contract, closing_scheduled, sold, unknown |
| exchange_type | deferred, reverse, improvement, unknown |
| identification_status | not_started, in_progress, submitted, received_confirmed, not_applicable, unknown |
| replacement_property_status | not_identified, identified, under_contract, closing_scheduled, closed, unknown |

## Labelling rules: enquiries
- **Location, value and closing date** describe the property whose closing is discussed. Work budgets are not the value.
- **Transaction stage** follows the same closing (the purchase, for a reverse enquiry). `closing_scheduled`: an exact
  upcoming date is given. `under_contract`: contract signed, no exact date. `sold`: closing already happened.
  `exploring`: nothing signed.
- **Exact dates only.** "February 3" is a date (next occurrence). "In about three weeks" is stored as text in
  `closing_timing_text`, and the exact date is listed as missing. The AI never calculates dates.
- **Missing information** is any of location, value, closing date, stage and exchange type that is not stated, plus
  sale status of the old property (reverse) and scope or timeline of works (improvement). Recall is reported
  separately for transaction enquiries and for general / unclear ones, together with precision, so that listing
  everything does not score well.
- **Human review** is required for contradictory, off-topic or too-vague enquiries. It is not scored for
  prompt-injection, eligibility and already-closed enquiries, where either answer is reasonable.
- **Priority** (code, not AI):
  - `urgent_review`: exact closing date 0 to 14 days away and something is missing.
  - `priority_review`: closing 0 to 14 days away with nothing missing; closing already happened; or closing timing
    given without an exact date; or the text mentions a near date that nobody has confirmed as the closing date or
    ruled out. (**Open question:** "by the end of next week" may deserve `urgent_review`.)
  - `standard_review`: everything else.
- Fields with no single right answer are listed in `unscored`; null labels are not scored.

## Labelling rules: cases
Dates are compared with the "as of" date. Only deferred cases get deadlines, and only when the
transfer and tax dates are present and the sale, purchase and tax dates are in a possible order; all others are
"manual review required", so EX-01 to EX-03 cannot fire for them.

| Rule | Fires when | Severity |
|------|-----------|----------|
| EX-01 | Identification deadline 0 to 10 days away, not confirmed ("submitted" is not confirmed) | action_required |
| EX-02 | Identification deadline passed, not confirmed | critical |
| EX-03 | Completion deadline 0 to 30 days away, replacement not closed | action_required |
| EX-03 | Completion deadline passed, replacement not closed (**proposed, not in the SOW**) | critical |
| EX-04 | Owner, exchange type or either status missing / unknown; transfer or tax date missing (deferred) | data_incomplete |
| EX-05 | 14 or more days since last update while a purchase, or the sale in a reverse case, is still open | stale |
| EX-06 | Received date before transfer, after the deadline, or disagreeing with the status; closed with no date, a future date or a date after the completion deadline; tax date before transfer; purchase and sale order not matching the exchange type | data_validation |

A replacement bought within the 45 days needs no separate identification, so EX-01 and EX-02 stay silent.

The proposed reverse and improvement rules are off by default, so these labels assume that they are off.

## Real vs synthetic
Everything is synthetic. Real wording, real status lists and approved rules can only come from the client (see
`blockers.md`). Names, companies, phone numbers (555-01xx) and emails (example.com) are fictional.

## Generator
`make data` runs `scripts/generate_data.py` with seed 1031 and a fixed "as of" date of 15 January 2027. It fills
locations, values and dates in several written styles, adds typos to about 30% of untagged narratives, and shuffles
records so IDs and order reveal nothing.

Case milestones never fall after the deadline they lead up to. A few transfer dates fall on weekends because the
threshold tests need exact day counts.

Narratives and labels are fixed templates (`scripts/synthetic_enquiries.py`, `synthetic_cases.py`), not LLM
calls at run time. **Limitation:** narratives, labels and expected flags were authored by an AI assistant (Claude) and checked
by a second Claude agent, not by a 1031 practitioner. They may be cleaner than real enquiries. The pipeline being scored uses a different provider (OpenAI), which reduces self-grading risk.

Planted difficulty: contradictions, form and narrative conflicts, prompt injection (enquiries and case notes),
off-topic and very short enquiries, an eligibility question, closings on day 0 and day 14, and case values just
inside and outside every threshold.

## Splits
`data/dev/` for tuning, `data/test/` held out. The two use different narratives and different cities.

## Ground truth
`data/ground_truth.json`, keyed by record ID. Expected deadlines were calculated with GNU `date` and flags assigned
per case, so the deadline engine is not marking its own work.

## Demo dates
Demo dates are stored as offsets and resolved on load, so warnings stay current. The one exception is a case sold on
20 November 2026, which shows the shortened period (completion 15 April 2027). It starts to raise EX-03 from 16 March 2027.
