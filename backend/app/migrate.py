"""Creates and updates the database tables by running the files in backend/migrations/versions, in order."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, inspect, text

from app import models  # noqa: F401  (register models)
from app.db import Base

BACKEND = Path(__file__).resolve().parents[1]
FIRST_REVISION = "0001"
LOCK_ID = 1031


def _config(connection: Connection) -> Config:
    config = Config(str(BACKEND / "alembic.ini"))
    config.attributes["connection"] = connection
    return config


def upgrade(engine: Engine) -> None:
    """Bring the database to the latest version. Does nothing if it is already there."""
    with engine.begin() as connection:
        if connection.dialect.name == "postgresql":
            # Two servers starting together must not run the same migration twice.
            connection.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": LOCK_ID})
        config = _config(connection)
        tables = set(inspect(connection).get_table_names())
        if "alembic_version" not in tables and "enquiries" in tables:
            # Made before migrations existed. The tables match the first migration, so only record that.
            command.stamp(config, FIRST_REVISION)
        command.upgrade(config, "head")


def recreate(engine: Engine) -> None:
    """Delete every table and build them again. All data is lost: local development and tests only."""
    with engine.begin() as connection:
        Base.metadata.drop_all(bind=connection)
        connection.execute(text("DROP TABLE IF EXISTS alembic_version"))
    upgrade(engine)
