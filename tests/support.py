"""Shared test helpers: fixtures, page walking and the contact-key scanner."""

from __future__ import annotations

from typing import Any

from app.seed import (  # noqa: F401  (re-exported for tests)
    DATETIME_FIELDS,
    FIXTURE_PATH,
    UUID_FIELDS,
    event_id,
    load_fixture,
    make_bulk_open_event,
    make_event,
    seed_fixture,
)

CONTACT_KEY_TOKENS = ("phone", "mobile", "email", "wechat")


def collect_keys(value: Any) -> set[str]:
    keys: set[str] = set()
    if isinstance(value, dict):
        for key, child in value.items():
            keys.add(str(key))
            keys |= collect_keys(child)
    elif isinstance(value, list):
        for child in value:
            keys |= collect_keys(child)
    return keys


def contact_keys_in(value: Any) -> set[str]:
    """Return lower-cased key names that look like contact fields, at any depth."""

    return {
        key.lower()
        for key in collect_keys(value)
        if any(token in key.lower() for token in CONTACT_KEY_TOKENS)
    }


def assert_no_contact_keys(payload: Any) -> None:
    found = contact_keys_in(payload)
    assert found == set(), "contact-like keys leaked into response: " + repr(sorted(found))


def walk_pages(client, tab: str, page_size: int, **params: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    cursor: str | None = None
    seen_cursors: set[str] = set()
    for _ in range(100):
        query = {"tab": tab, "page_size": page_size, **params}
        if cursor is not None:
            query["cursor"] = cursor
        response = client.get("/api/mini/events", params=query)
        assert response.status_code == 200, response.text
        body = response.json()
        items.extend(body["items"])
        cursor = body["next_cursor"]
        if cursor is None:
            return items
        assert cursor not in seen_cursors, "cursor repeated: " + cursor
        seen_cursors.add(cursor)
    raise AssertionError("pagination did not terminate within 100 pages")
