"""Update the database tables to the latest version (`make db-migrate`). Keeps the data. Safe to run again."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from alembic.runtime.migration import MigrationContext  # noqa: E402

from app.db import engine  # noqa: E402
from app.migrate import upgrade  # noqa: E402


def version() -> str | None:
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


before = version()
upgrade(engine)
print(f"Database version: {before or 'none'} -> {version()}")
