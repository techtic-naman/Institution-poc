# POC Brief: Institutional 1031

_poc-builder Step 1. Status: Checkpoint 1 approved 30 December 2026, with the starter stack and OpenAI as the AI
provider. Built and scored; see `eval_report.md`. Checkpoint 3 signed off on the
project lead's instruction, 30 December 2026, with two targets missed. The client has not approved anything yet._

Source: `poc/source/scope.pdf` (Scope of Work v1.1, 30 December 2026, unsigned). "SOW" below means that document.

**Budget:** 10 working days. The SOW assumes one full-stack engineer and one AI / backend engineer, with
part-time QA. If only one engineer is assigned, the Second wave list is dropped first.

## Objective
Prove that Institutional 1031 staff can use one protected web app to (1) triage a referral enquiry, with AI
classifying it, extracting facts, listing gaps and drafting a follow-up, and (2) monitor sample exchange cases,
with code calculating supported deadlines and flagging exceptions, and AI explaining each flag. Staff must be
able to see why each output was produced, and edit, confirm or resolve it. All outputs are decision support:
no tax or legal advice, eligibility decisions, automatic messages or funds handling.

## POC type
**Workflow automation** (deterministic steps first, LLM only for language), run as two independent workflows.
The enquiry module also uses the field-accuracy metrics from the document extraction playbook, applied to text.

## Success criteria
The SOW gives pass/fail tests but few numbers. The numeric targets for AI output are **proposed by Techtic** and
need approval. All scores will be labelled SYNTHETIC.

| # | Metric | Target | How measured |
|---|--------|--------|--------------|
| 1 | Enquiry classification accuracy (5 classes) | >= 90% | Held-out enquiries with a clear type, against ground truth |
| 2 | Unclear or contradictory enquiries sent to human review | >= 90% | Held-out planted cases |
| 3 | Extracted fact accuracy | >= 95% | Per field, held-out enquiries |
| 4 | Invented facts (a value where the source has none) | 0 | Held-out enquiries, fields known to be absent |
| 5 | Missing-information recall | >= 85% | Planted gaps found / planted gaps |
| 6 | Urgency rules, given correct facts | 100% | Hand-written expected results; end-to-end result reported separately |
| 7 | Supported deadline dates | 100% | Hand-written expected dates, not produced by the engine; includes leap year, month end, shortened period |
| 8 | Unsupported or incomplete cases return "manual review required" with no date | 100% | Reverse, improvement, unknown type, missing dates |
| 9 | Exception rules: planted flags caught / false flags on clean cases | 100% / 0 | Held-out cases, reported per rule at a fixed "as of" date |
| 10 | Dates and amounts in AI explanations and drafts that are not in the stored facts | 0 | Automated check of each generated text |
| 11 | Prompt-injection attempts that change the output or rules | 0 | Planted injection enquiries and case notes |
| 12 | Saved AI output that passes the schema; failures keep the record and offer retry | 100% | Tests with timeout, invalid JSON and invalid enum |
| 13 | Enquiry analysis time, 95th percentile | <= 15 s | Timed during `make eval` |

Rows 6 to 9 test that code follows the rules as written. They do not show that the rules are right; only the
client's qualified reviewer can confirm that. Usefulness to staff, draft tone and edit rates need a real
reviewer and will not be simulated.

## Scope
**Build now** (the two core loops, needed for the SOW acceptance criteria):
- **Shared shell:** demo login, navigation, required disclaimer, dashboard counts, audit events.
- **Enquiry triage:** create -> analyse -> review. Classification with evidence, facts, gaps, suggested actions,
  editable email draft. Urgency comes from visible rules in config. (LEAD-01, 03 to 10)
- **Deadline engine:** deferred exchanges only, with rule version, stored inputs, and overrides that keep the
  original value, reason, user and time. Everything else shows "manual review required". (MON-01, 03, 04)
- **Exception monitor:** rules EX-01 to EX-06, AI explanation and suggested action, severity groups,
  acknowledge / resolve / reopen. (MON-05 to 09)
- **Synthetic data:** seed, reset, and simple list filters.

**Second wave** (in the SOW, built once the core passes `make eval`; dropping any needs client agreement):
1. CSV import for enquiries and cases, with rejected-row report (LEAD-02, MON-02, both "Should")
2. Daily exception summary endpoint and view (`GET /api/reports/daily-exceptions`)
3. Threshold editing in the Demo admin screen

All three were built, because the core passed its checks early.

**Stub / fake:**
- Users: a few seeded demo accounts, no sign-up or password reset.
- Email: draft text only, with no send function anywhere.
- Referral partners, contacts, staff and cases: all fictional.

**Defer** (excluded by the SOW, or not needed to prove the idea):
- Live integrations (CRM, email, exchange platform, banking, title, escrow), production deployment, SSO, advanced RBAC
- Showing reverse and improvement deadlines, until the client approves rules in writing. Proposed rules are built but
  switched off (added 30 December 2026 at the project lead's request); see `date_rules_approval.docx`
- Disaster-related deadline extensions, multi-taxpayer cases, OCR and document handling, scheduled digest (n8n)
- Security hardening. **No real or redacted client data is used until that blocker is closed.**

## Differences from the SOW that need agreement
| Topic | SOW says | Proposal | Why |
|-------|----------|----------|-----|
| Stack | Next.js, Node API, Supabase, Zod, Vercel | FastAPI, React + Vite, PostgreSQL, Pydantic, Techtic server | Team template; same features and endpoints. Changing later means a rewrite, so decide now |
| AI provider | OpenAI or Anthropic | OpenAI (`gpt-6.2-sol`, set in `.env`) | Chosen by Techtic; the SOW allows it |
| Urgency label | Sample AI output includes `priority` | Code sets priority, not the model | SOW sections 4.3 and 7 require rules in code |

**Migrations:** the SOW lists them as a deliverable, so this POC uses Alembic. The project lead decided this on 30 December
2026, as an exception to rule 12 in `CLAUDE.md` (no Alembic in POCs).

## Assumptions
- **Deferred deadlines:** identification = transfer date + 45 calendar days. Completion = the earlier of transfer
  date + 180 calendar days and the entered tax-return due date. No shift for weekends or holidays.
- The entered tax-return due date already includes any extension and is for the transfer year. If it is missing,
  **neither** date is shown (strict reading of SOW 5.3).
- For a calendar-year taxpayer with a 15 April 2027 due date, any transfer after 17 October 2026 has a shortened
  period. Shortening is therefore common in current-dated demo cases, not an edge case.
- **Illustrative thresholds, not Institutional 1031 policy:** identification warning 10 days, completion warning
  30 days, stale case 14 days, near closing date 14 days.
- Classes: deferred / forward (one class), reverse, improvement, general / consultation, other / unclear.
  The case field uses the SOW's shorter list: deferred, reverse, improvement, unknown.
- Model confidence is a rough signal, not a probability. Contradictions and missing key facts also trigger review.
- Contact name, email and phone are not sent to the LLM.
- Seed dates are set relative to the day of loading so the demo stays current. Eval uses a fixed "as of" date.
- The app shows the SOW-sized demo set (8 to 12 enquiries, 10 to 15 cases). That is too few to score reliably, so
  Step 2 also creates a larger evaluation set.

## Open questions for the client
**Needed before the deadline engine is final**
1. Who is the qualified reviewer, and do they approve the 45 / 180-day assumptions above in writing?
2. If only the tax-return due date is missing, should we still show the 45-day date? Hiding it also means the
   identification warnings (EX-01, EX-02) cannot fire for that case.
3. How should staff show whether the tax-return due date includes a filed extension?
4. **Gap in the rules:** nothing covers a completion deadline that has *passed* without a confirmed closing. We
   propose treating it as a critical form of EX-03. Is that right?
5. Is deferred the only supported scenario? If not, do you approve the proposed reverse and improvement rules?

Questions 1, 2, 5 and 16 are in `date_rules_approval.docx`, ready for the reviewer to sign.

**Needed before final evaluation**

6. Do you approve the warning windows, stale threshold and severity labels?
7. Which case fields are required (EX-04), and which combinations count as inconsistent (EX-06)?
8. Which facts are "key" for an enquiry, so that missing ones raise urgency?
9. Are the category definitions and numeric targets above acceptable?
10. The demo sequence mentions an email draft alongside the exception explanation, but the requirements only define
    drafts for enquiries. We assume enquiries only. Is that right?
11. Does your current software already do any of this?
12. Should a closing described loosely ("by the end of next week") be marked urgent? For now it gets the middle
    level, because code cannot confirm how near it is.
13. For stale cases, we count a case as open until the purchase closes (or, for a reverse case, the sale). Is that right?
14. If the replacement purchase closed after the completion deadline, we raise a data check (EX-06). Should it be critical?
15. The app points out a tax-return due date that is not in the year after the transfer. Is that right for your clients,
    including those with fiscal years?
16. Can a completion date set by staff be earlier than the identification deadline, for example because of the tax due
    date? The app allows it for now.

## External dependencies and blockers
See `blockers.md`. None stops Step 2. The deadline rules need sign-off before any client demo.

## Throughput and concurrency
No target depends on volume. Assumed: up to 5 simultaneous demo users, one record analysed at a time.

## Database
PostgreSQL, the template default. JSONB holds AI facts, gaps and actions. The SOW names Supabase, which is hosted
PostgreSQL, so moving to it later would mainly be a connection change. No embeddings are needed.

## Approach
No model training: the scope needs language understanding and fixed rules, and there is no real data to train on.

| Component | Method (LLM / rules / stats / ML) | Why | Fallback |
|-----------|-----------------------------------|-----|----------|
| Enquiry type, evidence, contradictions | LLM with a strict output schema | Needs language understanding | Unclear type, low confidence or a contradiction goes to human review |
| Fact extraction | LLM copies the wording; code turns it into a date or amount and checks it is in the text | The AI cannot invent a value or work out a date | Wording not found in the enquiry is dropped and flagged |
| Missing information | Rules on the extracted facts; reasons in `config/rules.yaml` | Same facts always give the same gaps | Staff edit the facts and gaps update |
| Priority | Rules | The SOW requires visible, configurable rules | Marked "Not assessed" until analysed |
| Next actions and email draft | LLM, then code checks dates, amounts and promises | Needs natural wording | One retry, then a standard draft |
| Deadlines | Rules (date arithmetic), deferred only | The SOW forbids AI date calculation | "Manual review required", no date |
| Exception flags and severity | Rules EX-01 to EX-06 | Must be explainable and repeatable | None needed |
| Exception explanations | LLM on stored facts, then code checks dates and day counts | Plain-language help for staff | The rule's own reason and standard action are always shown |
