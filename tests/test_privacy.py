"""AC4: no organiser contact data reaches the JSON, checked recursively."""

from __future__ import annotations

import json

from app.schemas import EventItem
from tests.support import (
    CONTACT_KEY_TOKENS,
    assert_no_contact_keys,
    contact_keys_in,
    load_fixture,
    walk_pages,
)


def test_no_contact_keys_on_any_page(api) -> None:
    keys: set[str] = set()
    for tab in ("open", "upcoming", "recap"):
        for item in walk_pages(api, tab, page_size=3):
            keys |= set(item)
    assert keys, "feed returned no cards at all"
    leaked = {key for key in keys if any(token in key.lower() for token in CONTACT_KEY_TOKENS)}
    assert leaked == set()
    assert not {key for key in keys if "organizer" in key.lower()}


def test_response_text_contains_no_contact_values(api) -> None:
    doc = load_fixture()
    body_parts: list[str] = []
    for tab in ("open", "upcoming", "recap"):
        cursor = None
        for _ in range(10):
            params = {"tab": tab, "page_size": 3}
            if cursor:
                params["cursor"] = cursor
            response = api.get("/api/mini/events", params=params)
            body_parts.append(response.text)
            cursor = response.json()["next_cursor"]
            if cursor is None:
                break
    blob = "".join(body_parts)
    for raw in doc["events"]:
        assert raw["organizer_phone"] not in blob
        assert raw["organizer_email"] not in blob
        assert raw["organizer_wechat"] not in blob
        assert raw["organizer_name"] not in blob
    assert "@example.invalid" not in blob
    assert "demo_contact_" not in blob


def test_response_model_has_no_contact_fields() -> None:
    fields = set(EventItem.model_fields)
    assert not {name for name in fields if any(token in name for token in CONTACT_KEY_TOKENS)}
    expected = {
        "id",
        "title",
        "cover_url",
        "cover_w",
        "cover_h",
        "start_at",
        "end_at",
        "venue_name",
        "event_type",
        "access_level",
        "remaining",
        "waitlist_count",
        "badge",
        "locked",
    }
    assert fields == expected


def test_database_rows_really_do_hold_contact_data(session) -> None:
    from app.models import Event

    total = session.query(Event).count()
    with_phone = session.query(Event).filter(Event.organizer_phone != "").count()
    assert total == 20
    assert with_phone == 20


def test_scan_payload_shape() -> None:
    body = {
        "items": [{"id": "x", "venue_name": "一层多功能厅", "locked": False}],
        "next_cursor": None,
    }
    assert set(body) == {"items", "next_cursor"}
    assert set(body["items"][0]) <= {
        "id",
        "title",
        "cover_url",
        "cover_w",
        "cover_h",
        "start_at",
        "end_at",
        "venue_name",
        "event_type",
        "access_level",
        "remaining",
        "waitlist_count",
        "badge",
        "locked",
    }
    assert_no_contact_keys(body)


def test_scanner_detects_a_planted_phone_key() -> None:
    planted = {"items": [{"id": "x", "phone": "000-0000-0000"}]}
    assert contact_keys_in(planted) == {"phone"}


def test_scanner_detects_nested_and_variant_keys() -> None:
    planted = {"data": {"organizer": [{"WeChat": "demo"}]}, "list": [{"mobile": "1"}]}
    assert contact_keys_in(planted) == {"wechat", "mobile"}
