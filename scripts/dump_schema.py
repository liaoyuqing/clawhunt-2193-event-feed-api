"""Write docs/schema.sql from a live PostgreSQL 16 database.

The file is no longer compiled from SQLAlchemy metadata. The Alembic head
revision is applied to a scratch schema on the database named by
TEST_DATABASE_URL, and the resulting objects are read back from pg_catalog
(pg_attribute, pg_constraint, pg_index). The header records the server version
reported by select version(), so the DDL is traceable to the engine that
produced it.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.config import require_postgres_url  # noqa: E402
from app.db import make_engine  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
OUTPUT = REPO / "docs" / "schema.sql"
SCRATCH_SCHEMA = "schema_dump"


def scoped_url(database_url: str, schema: str) -> str:
    separator = "&" if "?" in database_url else "?"
    return database_url + separator + "options=" + quote("-csearch_path=" + schema, safe="")


def alembic_upgrade_head(database_url: str) -> None:
    config = Config(str(REPO / "alembic.ini"))
    config.set_main_option("script_location", (REPO / "migrations").as_posix())
    config.attributes["db_url"] = database_url
    command.upgrade(config, "head")


def columns(connection) -> list[str]:
    rows = connection.execute(
        text(
            "select a.attname, format_type(a.atttypid, a.atttypmod) as sql_type, "
            "a.attnotnull, pg_get_expr(d.adbin, d.adrelid) as default_expr "
            "from pg_attribute a "
            "left join pg_attrdef d on d.adrelid = a.attrelid and d.adnum = a.attnum "
            "where a.attrelid = 'events'::regclass and a.attnum > 0 and not a.attisdropped "
            "order by a.attnum"
        )
    ).all()
    rendered = []
    for name, sql_type, not_null, default_expr in rows:
        line = "\t" + name + " " + sql_type
        if default_expr:
            line += " DEFAULT " + default_expr
        if not_null:
            line += " NOT NULL"
        rendered.append(line)
    return rendered


def constraints(connection) -> list[str]:
    rows = connection.execute(
        text(
            "select conname, pg_get_constraintdef(oid) from pg_constraint "
            "where conrelid = 'events'::regclass and contype in ('p', 'u', 'c') "
            "order by conname"
        )
    ).all()
    return ["\tCONSTRAINT " + name + " " + definition for name, definition in rows]


def indexes(connection) -> list[str]:
    rows = connection.execute(
        text(
            "select pg_get_indexdef(indexrelid) from pg_index "
            "where indrelid = 'events'::regclass and not indisprimary "
            "order by indexrelid::regclass::text"
        )
    ).all()
    # pg_get_indexdef qualifies the table when the scratch schema is not on the
    # default search_path; the published DDL describes the table unqualified.
    return [row[0].replace(SCRATCH_SCHEMA + ".", "") + ";" for row in rows]


def main() -> int:
    database_url = require_postgres_url(os.environ.get("TEST_DATABASE_URL"), "TEST_DATABASE_URL")
    admin = make_engine(database_url)
    with admin.begin() as connection:
        connection.execute(text('drop schema if exists "' + SCRATCH_SCHEMA + '" cascade'))
        connection.execute(text('create schema "' + SCRATCH_SCHEMA + '"'))
    scoped = scoped_url(database_url, SCRATCH_SCHEMA)
    alembic_upgrade_head(scoped)
    engine = make_engine(scoped)
    with engine.connect() as connection:
        server_version = str(connection.execute(text("select version()")).scalar_one())
        body = ",\n".join(columns(connection) + constraints(connection))
        index_lines = indexes(connection)
    engine.dispose()
    with admin.begin() as connection:
        connection.execute(text('drop schema if exists "' + SCRATCH_SCHEMA + '" cascade'))
    admin.dispose()
    header = [
        "-- DDL for the mini event feed, exported from a live PostgreSQL 16 server.",
        "-- Applied revision: alembic head, executed against a scratch schema before reading",
        "-- the catalog back; nothing here is compiled from SQLAlchemy metadata.",
        "-- Server: " + server_version.split(" on ")[0],
        "-- Captured: " + datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "-- Method: alembic upgrade head, then pg_attribute / pg_constraint / pg_index.",
        "-- Timestamps are stored without a time zone, as naive UTC.",
        "",
        "CREATE TABLE events (",
    ]
    footer = [");", ""] + index_lines
    OUTPUT.write_text("\n".join(header + [body] + footer) + "\n", encoding="utf-8")
    print("wrote", OUTPUT)
    print("columns:", body.count("\n") + 1)
    print("indexes:", len(index_lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
