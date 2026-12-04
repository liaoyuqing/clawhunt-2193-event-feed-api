"""Capture PostgreSQL 16 evidence: server identity, redacted DSN and the raw Alembic cycle.

Writes docs/checks/pg16-database.log and docs/checks/no-sqlite-fallback.log.
Everything runs against the database named by TEST_DATABASE_URL; the migration
commands are pointed at a scratch schema so the evidence never depends on the
state the test fixtures leave behind.
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, text  # noqa: E402

from app.config import require_postgres_url  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
CHECKS = REPO / "docs" / "checks"
LOG = CHECKS / "pg16-database.log"
REFUSAL_LOG = CHECKS / "no-sqlite-fallback.log"
SCRATCH_SCHEMA = "alembic_evidence"


def masked(url: str) -> str:
    """Return the connection string with credentials and host removed."""

    parts = urlsplit(url)
    user = parts.netloc.split("@")[0].split(":")[0] if "@" in parts.netloc else ""
    netloc = user + ":***@<host>:<port>" if user else "<host>:<port>"
    return urlunsplit((parts.scheme, netloc, parts.path, "", ""))


def scoped(url: str, schema: str) -> str:
    """Pin every connection in the Alembic run to one scratch schema."""

    parts = urlsplit(url)
    options = "options=" + quote("-csearch_path=" + schema, safe="")
    query = parts.query + "&" + options if parts.query else options
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, parts.fragment))


def admin_engine(url: str):
    """A URL without the search_path option, so schema DDL sees the whole database."""

    parts = urlsplit(url)
    plain = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    return create_engine(plain, future=True)


def run(command: list[str], env: dict[str, str]) -> tuple[int, str]:
    result = subprocess.run(
        command,
        cwd=str(REPO),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    output = ((result.stdout or "") + (result.stderr or "")).strip()
    return result.returncode, output


def table_count(engine) -> int:
    with engine.connect() as connection:
        return connection.execute(
            text("select count(*) from information_schema.tables where table_schema = :s"),
            {"s": SCRATCH_SCHEMA},
        ).scalar_one()


def refusal_evidence(clean_env: dict[str, str]) -> str:
    """Prove the suite refuses to run without a PostgreSQL URL."""

    code, output = run([sys.executable, "-m", "pytest", "-q", "tests/test_tabs.py"], clean_env)
    output = output.replace(str(REPO), "<repo>")
    body = [
        "# Refusal when the required variable is missing",
        "# command: python -m pytest -q tests/test_tabs.py  (TEST_DATABASE_URL unset)",
        "# EXIT: " + str(code),
        "",
        output or "<no output>",
        "",
        "RESULT: " + ("PASS" if code != 0 and "TEST_DATABASE_URL" in output else "FAIL"),
    ]
    REFUSAL_LOG.write_text(NEWLINE.join(body) + NEWLINE, encoding="utf-8")
    return NEWLINE.join(body)


def main() -> int:
    url = require_postgres_url(os.environ.get("TEST_DATABASE_URL"), "TEST_DATABASE_URL")
    CHECKS.mkdir(parents=True, exist_ok=True)
    admin = admin_engine(url)
    with admin.begin() as connection:
        connection.execute(text(drop_sql()))
        connection.execute(text("create schema " + quoted_schema()))
        version = connection.execute(text("select version()")).scalar_one()
        number = connection.execute(text("show server_version_num")).scalar_one()
    env = dict(os.environ)
    env["MINI_EVENTS_DATABASE_URL"] = scoped(url, SCRATCH_SCHEMA)
    env["PYTHONPATH"] = "."
    env["PYTHONIOENCODING"] = "utf-8"

    lines = [
        "# PostgreSQL 16 evidence for the mini event feed API",
        "# captured: " + datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "# database: " + Path(urlsplit(url).path).name,
        "# scratch schema used for the migration cycle: " + SCRATCH_SCHEMA,
        "",
        "## A. Server identity",
        "# select version()",
        version,
        "# show server_version_num",
        str(number),
        "# connection string, password and host masked",
        masked(url),
        "",
        "## B. Migration cycle on that server",
        "# every command runs with MINI_EVENTS_DATABASE_URL pinned to the scratch schema",
    ]
    steps = [
        ("upgrade head", ["-m", "alembic", "upgrade", "head"]),
        ("downgrade -1", ["-m", "alembic", "downgrade", "-1"]),
        ("upgrade head (second run)", ["-m", "alembic", "upgrade", "head"]),
        ("check", ["-m", "alembic", "check"]),
    ]
    ok = True
    counts: list[str] = []
    for label, tail in steps:
        command = [sys.executable] + tail
        code, output = run(command, env)
        ok = ok and code == 0
        seen = table_count(admin)
        counts.append(label + " -> " + str(seen) + " tables")
        lines.append("")
        lines.append("# " + label)
        lines.append("# command: python " + " ".join(tail))
        lines.append("# EXIT: " + str(code))
        lines.append("# tables in the scratch schema afterwards: " + str(seen))
        lines.append(output or "<no output>")
    with admin.begin() as connection:
        connection.execute(text(drop_sql()))
    admin.dispose()
    lines.extend([
        "",
        "## C. Result",
        "# table counts observed after each step: " + "; ".join(counts),
        "RESULT: " + ("PASS" if ok else "FAIL"),
    ])
    blob = NEWLINE.join(lines) + NEWLINE
    password = urlsplit(url).password or ""
    for needle, token in ((url, masked(url)), (password, "***"), (str(REPO), "<repo>")):
        if needle:
            blob = blob.replace(needle, token)
    leftovers = [line for line in blob.splitlines() if str(REPO) in line]
    if password and password in blob:
        leftovers.append("<password still present>")
    LOG.write_text(blob, encoding="utf-8")

    clean_env = dict(os.environ)
    clean_env.pop("TEST_DATABASE_URL", None)
    clean_env["PYTHONPATH"] = "."
    clean_env["PYTHONIOENCODING"] = "utf-8"
    refusal = refusal_evidence(clean_env)

    print(blob)
    print(refusal)
    print("unresolved lines:", len(leftovers))
    return 0 if ok and not leftovers else 1


def quoted_schema() -> str:
    return '"' + SCRATCH_SCHEMA + '"'


def drop_sql() -> str:
    return "drop schema if exists " + quoted_schema() + " cascade"


NEWLINE = chr(10)


if __name__ == "__main__":
    raise SystemExit(main())
