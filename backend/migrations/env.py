"""Alembic entry point. The app passes its own connection; the `alembic` command opens one."""

import sqlalchemy as sa
from alembic import context

from app import models
from app.db import Base, engine


def render_type(kind, item, autogen):
    """Write our own column types as plain ones, so a migration never depends on the app's code."""
    if kind == "type" and isinstance(item, models.UTCDateTime):
        return "sa.DateTime(timezone=True)"
    if kind == "type" and isinstance(item, sa.JSON):
        autogen.imports.add("from sqlalchemy.dialects import postgresql")
        return 'sa.JSON().with_variant(postgresql.JSONB(), "postgresql")'
    return False


def run(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        render_item=render_type,
        # SQLite cannot alter most columns, so Alembic rebuilds the table instead.
        render_as_batch=connection.dialect.name == "sqlite",
    )
    with context.begin_transaction():
        context.run_migrations()


given = context.config.attributes.get("connection")
if given is not None:
    run(given)
else:
    with engine.connect() as own:
        run(own)
