"""Load the 20 fictional activities from fixtures/events.json."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.clock import from_iso_z
from app.models import Event

FIXTURE_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "events.json"

DATETIME_FIELDS = (
    "start_at",
    "end_at",
    "signup_start_at",
    "signup_end_at",
    "published_at",
    "created_at",
    "updated_at",
    "deleted_at",
)
UUID_FIELDS = ("id", "org_id", "site_id")


def load_fixture(path: Path | None = None) -> dict[str, Any]:
    return json.loads((path or FIXTURE_PATH).read_text(encoding="utf-8"))


def event_id(index: int) -> str:
    return "21930000-0000-4000-8000-" + str(index).zfill(12)


def make_event(raw: dict[str, Any]) -> Event:
    data = dict(raw)
    for field in DATETIME_FIELDS:
        value = data.get(field)
        data[field] = None if value is None else from_iso_z(value).replace(tzinfo=None)
    for field in UUID_FIELDS:
        data[field] = uuid.UUID(str(data[field]))
    return Event(**data)


def seed_fixture(session: Session, doc: dict[str, Any] | None = None) -> dict[str, Any]:
    doc = doc or load_fixture()
    for raw in doc["events"]:
        session.add(make_event(raw))
    session.commit()
    return doc


def make_bulk_open_event(index: int, now: datetime) -> Event:
    """Synthetic open-tab rows used by pagination tests (not part of the fixture)."""

    base = now.replace(tzinfo=None)
    return Event(
        id=uuid.UUID("21930000-0000-4000-9000-" + str(index).zfill(12)),
        org_id=uuid.UUID("7b2d9f14-3c58-4a6e-9d0f-1e2a3b4c5d6e"),
        site_id=uuid.UUID("3f6c1a52-9d4e-4f2b-8c11-6a7d5e9b0a21"),
        title="批量分页样例 " + str(index),
        cover_url="/media/covers/bulk-" + str(index) + ".jpg",
        cover_w=1200,
        cover_h=800,
        start_at=base + timedelta(days=20, minutes=index),
        end_at=base + timedelta(days=20, minutes=index + 60),
        signup_start_at=base - timedelta(days=3),
        signup_end_at=base + timedelta(hours=1, minutes=index),
        venue_name="一层多功能厅",
        event_type="salon",
        access_level="public",
        capacity=50,
        confirmed_count=1,
        waitlist_count=0,
        recap_status="none",
        status="published",
        published_at=base - timedelta(days=10),
        organizer_name="筹备组 A",
        organizer_phone="000-0000-9001",
        organizer_email="bulk@example.invalid",
        organizer_wechat="demo_bulk",
        created_at=base - timedelta(days=10),
        created_by="seed",
        updated_at=base - timedelta(days=10),
        deleted_at=None,
        notes=None,
    )
