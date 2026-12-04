"""Alembic environment wired to the application metadata."""

from __future__ import annotations

import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import create_engine, pool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import load_settings, require_postgres_url  # noqa: E402
from app.models import Base  # noqa: E402

config = context.config

if config.config_file_name is not None and not (config.get_main_option("sqlalchemy.url") or ""):
    try:
        fileConfig(config.config_file_name)
    except Exception:
        pass

target_metadata = Base.metadata


def database_url() -> str:
    """Resolve the target URL: -x/ini override, then programmatic attribute, then env."""

    override = (config.get_main_option("sqlalchemy.url") or "").strip()
    if override:
        return require_postgres_url(override, "sqlalchemy.url")
    attribute = config.attributes.get("db_url")
    if attribute:
        return require_postgres_url(str(attribute), "test database URL")
    return require_postgres_url(load_settings().database_url, "MINI_EVENTS_DATABASE_URL")


def run_migrations_offline() -> None:
    context.configure(
        url=database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(database_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
