"""Fixtures backed by a real PostgreSQL 16 database from TEST_DATABASE_URL.

There is deliberately no SQLite fallback. The work order names PostgreSQL 16,
and the properties this suite proves - keyset ordering, timestamp comparison at
the signup deadline, cursor round trips - depend on the engine and its collation,
so the suite refuses to run on anything else instead of quietly switching to an
embedded database.

The target database is disposable: the schema is dropped and recreated once per
session and the events table is truncated before every test, so a run never
depends on leftover rows.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from app.config import require_postgres_url
from app.db import make_session_factory
from app.main import create_app
from app.models import Base
from tests.support import load_fixture, seed_fixture

DATABASE_URL = require_postgres_url(os.environ.get("TEST_DATABASE_URL"), "TEST_DATABASE_URL")


@pytest.fixture(scope="session")
def database_url() -> str:
    return DATABASE_URL


@pytest.fixture(scope="session")
def fixture_doc() -> dict:
    return load_fixture()


@pytest.fixture()
def fixed_now(fixture_doc: dict) -> datetime:
    from app.clock import from_iso_z

    return from_iso_z(fixture_doc["now"])


@pytest.fixture(scope="session")
def db_engine() -> Iterator[Engine]:
    """One engine on the target database, with the schema rebuilt once per session."""

    engine = create_engine(DATABASE_URL, future=True, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            version = str(connection.execute(text("select version()")).scalar_one())
        if "PostgreSQL 16" not in version:
            pytest.exit(
                "TEST_DATABASE_URL must point at PostgreSQL 16; the server reports: "
                + version.split(",")[0]
            )
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        yield engine
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def engine(db_engine: Engine) -> Engine:
    """Session engine; the events table is emptied so tests cannot see each other."""

    with db_engine.begin() as connection:
        connection.execute(text("truncate table events"))
    return db_engine


@pytest.fixture()
def session(engine, fixture_doc: dict) -> Iterator[Session]:
    factory = make_session_factory(engine)
    db = factory()
    seed_fixture(db, fixture_doc)
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def api(engine, session, fixed_now: datetime) -> Iterator[TestClient]:
    app = create_app(
        database_url=DATABASE_URL,
        now_provider=lambda: fixed_now,
        trust_identity_headers=True,
    )
    built = app.state.engine
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    try:
        with TestClient(app) as client:
            yield client
    finally:
        built.dispose()
