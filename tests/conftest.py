"""Fixtures: one in-memory SQLite database per test, fixed clock, TestClient."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import make_engine, make_session_factory
from app.main import create_app
from app.models import Base
from tests.support import load_fixture, seed_fixture


@pytest.fixture(scope="session")
def fixture_doc() -> dict:
    return load_fixture()


@pytest.fixture()
def fixed_now(fixture_doc: dict) -> datetime:
    from app.clock import from_iso_z

    return from_iso_z(fixture_doc["now"])


@pytest.fixture()
def engine():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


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
        database_url="sqlite+pysqlite:///:memory:",
        now_provider=lambda: fixed_now,
        trust_identity_headers=True,
    )
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    with TestClient(app) as client:
        yield client
