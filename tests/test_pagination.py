"""AC2 and AC3: keyset pagination never repeats or drops a row; page size cap."""

from __future__ import annotations

import base64
import json

import pytest

from tests.support import event_id, make_bulk_open_event, walk_pages

OPEN_IDS = [event_id(i) for i in (2, 3, 4, 5, 6, 1)]
UPCOMING_IDS = [event_id(i) for i in (10, 11, 12, 8, 7, 9, 13)]
RECAP_IDS = [event_id(i) for i in (15, 14, 16, 17)]


@pytest.mark.parametrize(
    ("tab", "expected"),
    [("open", OPEN_IDS), ("upcoming", UPCOMING_IDS), ("recap", RECAP_IDS)],
)
def test_walking_all_pages_returns_exactly_the_expected_set(api, tab, expected) -> None:
    items = walk_pages(api, tab, page_size=3)
    ids = [item["id"] for item in items]
    assert ids == expected
    assert len(ids) == len(set(ids)), "duplicate rows while paging"
    assert set(ids) == set(expected)


@pytest.mark.parametrize("tab", ["open", "upcoming", "recap"])
def test_page_size_one_walk_is_complete_and_ordered(api, tab) -> None:
    expected = {"open": OPEN_IDS, "upcoming": UPCOMING_IDS, "recap": RECAP_IDS}[tab]
    items = walk_pages(api, tab, page_size=1)
    assert [item["id"] for item in items] == expected


def test_last_page_has_null_cursor_and_earlier_pages_do_not(api) -> None:
    first = api.get("/api/mini/events", params={"tab": "open", "page_size": 4}).json()
    assert first["next_cursor"] is not None
    second = api.get(
        "/api/mini/events",
        params={"tab": "open", "page_size": 4, "cursor": first["next_cursor"]},
    ).json()
    assert second["next_cursor"] is None
    assert len(second["items"]) == 2


def test_cursor_from_another_tab_is_rejected(api) -> None:
    first = api.get("/api/mini/events", params={"tab": "open", "page_size": 2}).json()
    response = api.get(
        "/api/mini/events",
        params={"tab": "recap", "cursor": first["next_cursor"]},
    )
    assert response.status_code == 422
    assert "different tab" in response.json()["detail"][0]["msg"]


@pytest.mark.parametrize(
    "bad_cursor",
    [
        "not-base64-@@@",
        "e30",  # base64 of {}
        base64.urlsafe_b64encode(b'{"i":"x","k":1,"t":"open","v":1}').decode().rstrip("="),
        base64.urlsafe_b64encode(b'{"i":"21930000-0000-4000-8000-000000000001","k":1,"t":"open","v":99}')
        .decode()
        .rstrip("="),
        "A" * 600,
    ],
)
def test_malformed_cursors_are_422(api, bad_cursor) -> None:
    response = api.get("/api/mini/events", params={"tab": "open", "cursor": bad_cursor})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", "cursor"]


def test_tampered_cursor_payload_is_422(api) -> None:
    first = api.get("/api/mini/events", params={"tab": "open", "page_size": 2}).json()
    raw = base64.urlsafe_b64decode(first["next_cursor"] + "=" * (-len(first["next_cursor"]) % 4))
    payload = json.loads(raw)
    payload["k"] = -1
    tampered = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    response = api.get("/api/mini/events", params={"tab": "open", "cursor": tampered})
    assert response.status_code == 422
    assert "out of range" in response.json()["detail"][0]["msg"]


def test_page_size_fifty_is_capped_at_twenty(api, session, fixed_now) -> None:
    for index in range(1, 26):
        session.add(make_bulk_open_event(index, fixed_now))
    session.commit()
    response = api.get("/api/mini/events", params={"tab": "open", "page_size": 50})
    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 20
    assert body["next_cursor"] is not None


def test_page_size_above_cap_still_walks_without_gaps(api, session, fixed_now) -> None:
    for index in range(1, 26):
        session.add(make_bulk_open_event(index, fixed_now))
    session.commit()
    items = walk_pages(api, "open", page_size=50)
    ids = [item["id"] for item in items]
    assert len(ids) == 31
    assert len(ids) == len(set(ids))
    assert set(OPEN_IDS) <= set(ids)


def test_page_size_zero_and_negative_are_422(api) -> None:
    for value in (0, -1):
        response = api.get("/api/mini/events", params={"tab": "open", "page_size": value})
        assert response.status_code == 422


def test_default_page_size_is_ten(api, session, fixed_now) -> None:
    for index in range(1, 26):
        session.add(make_bulk_open_event(index, fixed_now))
    session.commit()
    response = api.get("/api/mini/events", params={"tab": "open"})
    assert response.status_code == 200
    assert len(response.json()["items"]) == 10
