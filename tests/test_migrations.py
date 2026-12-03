"""Alembic migration parity with the SQLAlchemy metadata."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.models import Base

REPO = Path(__file__).resolve().parents[1]


def make_config(path: Path) -> Config:
    config = Config(str(REPO / "alembic.ini"))
    config.set_main_option("script_location", str(REPO / "migrations"))
    config.set_main_option("sqlalchemy.url", "sqlite+pysqlite:///" + path.as_posix())
    return config


def test_upgrade_creates_events_table(tmp_path):
    config = make_config(tmp_path / "upgrade.sqlite3")
    command.upgrade(config, "head")
    engine = create_engine(config.get_main_option("sqlalchemy.url"))
    try:
        inspector = inspect(engine)
        columns = {column["name"] for column in inspector.get_columns("events")}
        indexes = {index["name"] for index in inspector.get_indexes("events")}
    finally:
        engine.dispose()
    assert columns == {column.name for column in Base.metadata.tables["events"].columns}
    expected = {"ix_events_site_id", "ix_events_start_at", "ix_events_end_at", "ix_events_signup_end_at"}
    assert expected <= indexes


def test_downgrade_removes_table(tmp_path):
    config = make_config(tmp_path / "downgrade.sqlite3")
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    engine = create_engine(config.get_main_option("sqlalchemy.url"))
    try:
        present = inspect(engine).has_table("events")
    finally:
        engine.dispose()
    assert present is False
