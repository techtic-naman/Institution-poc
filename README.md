# Institutional 1031 AI PoC

One protected web app with two modules, built from the Techtic POC starter:

1. **Referral enquiry triage:** AI suggests the enquiry type, facts, next steps and an email draft. Rules set the
   priority and list what is missing. Staff edit, confirm and review.
2. **Exchange deadline and exception monitor:** code calculates deadlines for deferred exchanges and raises
   exceptions. AI explains them. Staff acknowledge, resolve or override with a reason.

**PoC with synthetic data only.** Do not enter real client information. The deadline rules and thresholds are
illustrative and have not been approved by a tax professional. The app never sends messages.

## Prerequisites
- Python 3.10+, Node 20.19+ or 22.12+, PostgreSQL running locally, and an OpenAI API key

## Quick start
```bash
make setup     # creates .env from .env.example and installs dependencies
# edit .env (see below)
make db-create
make db-check
make dev       # backend :8000, frontend :5173
```
Open http://localhost:5173. The first start creates the tables and loads the sample data. Pick a demo account and
use the `DEMO_PASSWORD` from `.env`. Walkthrough: [poc/demo_script.md](poc/demo_script.md).

The **Download test data** button on the Dashboard saves a ZIP with the made-up demo and test records as CSV files, plus
the expected answers for the test records. It never includes records from the database.

## Settings in `.env`
| Name | Purpose |
|------|---------|
| `DATABASE_URL` | PostgreSQL connection |
| `OPENAI_API_KEY`, `LLM_MODEL` | AI provider key and model. Used only by the backend |
| `DEMO_PASSWORD` | Shared password for the four demo accounts |
| `SESSION_SECRET` | Random text of 32 or more characters that signs login sessions |
| `VITE_API_URL` | Backend address used by the frontend |
| `CORS_ORIGINS` | Frontend addresses allowed to call the backend, as a JSON list. Needed on a server |

Rules, thresholds and AI prompts are in `config/`. Restart the backend after changing them.

## Date rules
Only deferred exchanges get calculated dates. Rules for reverse and improvement exchanges are built but **not approved**,
so they are off and those cases show "Manual review required". An administrator can switch them on under **Demo admin** for
an internal look; resetting the demo data switches them off again. After the client signs
[poc/date_rules_approval.docx](poc/date_rules_approval.docx), set `enabled` and a new version name in `config/rules.yaml`.

## Make targets
| Target | What it does |
|--------|--------------|
| `make env` | Copy `.env.example` to `.env` if missing |
| `make setup` | `env`, then create `backend/.venv` and install Python and npm dependencies |
| `make dev` | Run backend (8000) and frontend (5173). Does not start a database |
| `make test` | pytest for `backend/tests` and `eval/` (SQLite unless `TEST_DATABASE_URL` is set) |
| `make lint` | ruff on `backend`, `scripts`, `eval` |
| `make data` | Run `scripts/generate_data.py` |
| `make eval` | Score the pipeline on `data/test` (calls OpenAI, about 30 seconds) and write `eval/results.json` |
| `make seed` | Delete all records and reload the sample data (local only) |
| `make db-create` | Create this POC's Postgres database if missing (local only) |
| `make db-check` | Test the database connection |
| `make db-migrate` | Update the tables to the latest version and keep the data. The app also does this when it starts |
| `make db-revision m="what changed"` | Create a new migration after changing `backend/app/models.py`. Read it before using it |
| `make db-reset` | Delete all tables and data, then create the tables again (local only, asks to confirm, `FORCE=1` skips) |

## Layout
```
backend/    FastAPI app (app/), database migrations (migrations/versions/), tests
frontend/   Vite + React + TypeScript
poc/        brief, data spec, blockers, eval report, demo script
data/       dev/ (tuning), test/ (held out), ground_truth.json
eval/       metrics.py, run_eval.py, results.json
scripts/    generate_data.py, seed_demo.py, db_create.py, db_check.py, db_migrate.py, db_reset.py
config/     tunable thresholds, rules, prompts
docs/       local-database.md, deploy.md, recipes/
.claude/    skill, subagents, lint hook
```
