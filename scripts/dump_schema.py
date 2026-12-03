"""Dump the PostgreSQL 16 DDL implied by the SQLAlchemy metadata to docs/schema.sql."""

from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.models import Base  # noqa: E402

DOCS = Path(__file__).resolve().parents[1] / "docs"


def main() -> int:
    dialect = postgresql.dialect()
    lines = [
        "-- DDL for the mini event feed, compiled from the SQLAlchemy 2 metadata",
        "-- Target: PostgreSQL 16. Timestamps are stored as naive UTC.",
        "",
    ]
    for table in Base.metadata.sorted_tables:
        lines.append(str(CreateTable(table).compile(dialect=dialect)).strip() + ";")
        for index in sorted(table.indexes, key=lambda item: item.name or ""):
            lines.append(str(CreateIndex(index).compile(dialect=dialect)).strip() + ";")
        lines.append("")
    out = DOCS / "schema.sql"
    out.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    print("tables dumped:", len(Base.metadata.sorted_tables))
    print("statements written:", sum(1 for line in lines if line.endswith(";")))
    print("file:", out.relative_to(Path(__file__).resolve().parents[1]).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
