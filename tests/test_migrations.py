"""Alembic migration parity, executed against the PostgreSQL 16 test database."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from app.models import Base

REPO = Path(__file__).resolve().parents[1]
EXPECTED_INDEXES = {
    "ix_events_site_id",
    "ix_events_start_at",
    "ix_events_end_at",
    "ix_events_signup_end_at",
}


def scoped_url(database_url: str, schema: str) -> str:
    """Same PostgreSQL database, but unqualified objects land in a scratch schema."""

    if "options=" in database_url:
        raise ValueError("TEST_DATABASE_URL must not carry its own options parameter")
    separator = "&" if "?" in database_url else "?"
    return database_url + separator + "options=" + quote("-csearch_path=" + schema, safe="")


@pytest.fixture()
def scratch_schema(database_url: str) -> Iterator[str]:
    """A throw-away schema so the migration under test cannot touch the test tables."""

    schema = "mig_" + uuid.uuid4().hex[:12]
    admin = create_engine(database_url, future=True)
    with admin.begin() as connection:
        connection.execute(text('create schema "' + schema + '"'))
    try:
        yield schema
    finally:
        with admin.begin() as connection:
            connection.execute(text('drop schema if exists "' + schema + '" cascade'))
        admin.dispose()


def make_config(database_url: str, schema: str) -> Config:
    """Alembic config pointed at the scratch schema through the env.py attribute."""

    config = Config(str(REPO / "alembic.ini"))
    config.set_main_option("script_location", (REPO / "migrations").as_posix())
    config.attributes["db_url"] = scoped_url(database_url, schema)
    return config


def test_upgrade_creates_the_events_table(scratch_schema: str, database_url: str) -> None:
    config = make_config(database_url, scratch_schema)
    command.upgrade(config, "head")
    engine = create_engine(config.attributes["db_url"], future=True)
    try:
        inspector = inspect(engine)
        columns = {column["name"] for column in inspector.get_columns("events")}
        indexes = {index["name"] for index in inspector.get_indexes("events")}
    finally:
        engine.dispose()
    assert columns == {column.name for column in Base.metadata.tables["events"].columns}
    assert EXPECTED_INDEXES <= indexes


def test_downgrade_removes_the_table(scratch_schema: str, database_url: str) -> None:
    config = make_config(database_url, scratch_schema)
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    engine = create_engine(config.attributes["db_url"], future=True)
    try:
        present = inspect(engine).has_table("events")
    finally:
        engine.dispose()
    assert present is False
