"""Uses its own SQLite files. Set TEST_DATABASE_URL to run the first two on PostgreSQL as well."""

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

from app import migrate
from app.db import Base
from app.db import engine as app_engine


@pytest.fixture(params=["file", "app"])
def engine(request, tmp_path):
    chosen = create_engine(f"sqlite:///{tmp_path / 'm.db'}") if request.param == "file" else app_engine
    migrate.recreate(chosen)
    return chosen


def differences(engine) -> list:
    with engine.connect() as connection:
        return compare_metadata(MigrationContext.configure(connection), Base.metadata)


def test_migrations_build_exactly_what_the_models_describe(engine):
    assert differences(engine) == []
    migrate.upgrade(engine)  # running it again changes nothing
    assert differences(engine) == []


def test_every_migration_can_be_undone(engine):
    with engine.begin() as connection:
        command.downgrade(migrate._config(connection), "base")
    assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    migrate.upgrade(engine)
    assert differences(engine) == []


def test_database_made_before_migrations_keeps_its_data(engine):
    with engine.begin() as connection:
        command.downgrade(migrate._config(connection), migrate.FIRST_REVISION)
        connection.execute(text("DROP TABLE alembic_version"))
        connection.execute(
            text("INSERT INTO referral_partners (id, name, type) VALUES (1, 'Kept', 'broker')")
        )
    migrate.upgrade(engine)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT name FROM referral_partners")) == "Kept"
        assert connection.scalar(text("SELECT count(*) FROM alembic_version")) == 1
    assert differences(engine) == []
