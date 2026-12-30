SHELL := /bin/bash
VENV := backend/.venv
PY := $(VENV)/bin/python
RUFF := $(VENV)/bin/ruff

.PHONY: env setup dev test lint data eval seed db-create db-check db-reset db-migrate db-revision

env:
	@if [ -f .env ]; then echo ".env already exists."; \
	else cp .env.example .env; echo "Created .env. Edit .env with your Postgres user/password and a database name for this POC."; fi

setup: env
	python3 -m venv $(VENV)
	$(PY) -m pip install -q --upgrade pip
	$(PY) -m pip install -q -r backend/requirements.txt
	cd frontend && npm install

# Postgres must already be running; make does not start any database.
dev:
	@trap 'kill 0' INT TERM EXIT; \
	(cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000) & \
	(cd frontend && npm run dev) & \
	wait

test:
	cd backend && .venv/bin/python -m pytest -q tests ../eval

lint:
	$(RUFF) check --config backend/pyproject.toml backend scripts eval

data:
	$(PY) scripts/generate_data.py

eval:
	$(PY) eval/run_eval.py

seed:
	$(PY) scripts/seed_demo.py

db-create:
	$(PY) scripts/db_create.py

db-check:
	$(PY) scripts/db_check.py

# The app also does this when it starts.
db-migrate:
	$(PY) scripts/db_migrate.py

# After changing backend/app/models.py: make db-revision m="what changed"
db-revision:
	cd backend && last=$$(ls migrations/versions | grep -oE '^[0-9]{4}' | sort | tail -1) && \
	.venv/bin/alembic revision --autogenerate --rev-id $$(printf '%04d' $$((10#$$last + 1))) -m "$(m)" && \
	.venv/bin/ruff format -q migrations && .venv/bin/ruff check -q --fix migrations

db-reset:
	$(PY) scripts/db_reset.py
