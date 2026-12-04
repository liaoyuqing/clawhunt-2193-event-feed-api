"""Export the OpenAPI fragment for GET /api/mini/events to docs/openapi-events.json."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import require_postgres_url  # noqa: E402
from app.main import create_app  # noqa: E402

DOCS = Path(__file__).resolve().parents[1] / "docs"


def schema_refs(node: Any, found: set[str]) -> None:
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
            found.add(ref.rsplit("/", 1)[-1])
        for child in node.values():
            schema_refs(child, found)
    elif isinstance(node, list):
        for child in node:
            schema_refs(child, found)


def main() -> int:
    # The factory needs a database URL even though exporting the schema never
    # opens a connection, so the variable has to be present in the environment.
    database_url = require_postgres_url(os.environ.get("MINI_EVENTS_DATABASE_URL"), "MINI_EVENTS_DATABASE_URL")
    app = create_app(database_url=database_url)
    spec = app.openapi()
    operation = spec["paths"]["/api/mini/events"]
    library = spec["components"]["schemas"]
    wanted: set[str] = set()
    schema_refs(operation, wanted)
    pending = list(wanted)
    while pending:
        name = pending.pop()
        extra: set[str] = set()
        schema_refs(library[name], extra)
        for item in extra - wanted:
            wanted.add(item)
            pending.append(item)
    fragment = {
        "openapi": spec["openapi"],
        "info": spec["info"],
        "paths": {"/api/mini/events": operation},
        "components": {"schemas": {name: library[name] for name in sorted(wanted)}},
    }
    out = DOCS / "openapi-events.json"
    out.write_text(json.dumps(fragment, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("paths exported:", len(fragment["paths"]))
    print("schema components exported:", len(fragment["components"]["schemas"]))
    print("openapi version:", fragment["openapi"])
    print("file:", out.relative_to(Path(__file__).resolve().parents[1]).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
