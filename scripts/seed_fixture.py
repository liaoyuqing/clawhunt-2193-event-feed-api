"""Create the schema and load the 20 fictional activities."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import load_settings, require_postgres_url  # noqa: E402
from app.db import make_engine, make_session_factory  # noqa: E402
from app.models import Base, Event  # noqa: E402
from app.seed import seed_fixture  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed the mini event feed database")
    parser.add_argument("--database-url", default=None, help="SQLAlchemy URL (default: env)")
    parser.add_argument("--reset", action="store_true", help="Drop existing tables first")
    args = parser.parse_args()
    url = require_postgres_url(args.database_url or load_settings().database_url, "MINI_EVENTS_DATABASE_URL")
    engine = make_engine(url)
    if args.reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    try:
        seed_fixture(session)
        total = session.query(Event).count()
        types = session.query(Event.event_type).distinct().count()
    finally:
        session.close()
        engine.dispose()
    print("schema created for tables:", len(Base.metadata.tables))
    print("fixture rows inserted:", total)
    print("distinct event types:", types)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
