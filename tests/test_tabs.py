"""AC1: boundary fixtures and the three tab membership rules."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest

from tests.support import event_id, make_bulk_open_event, walk_pages

OPEN_IDS = [event_id(i) for i in (2, 3, 4, 5, 6, 1)]
UPCOMING_IDS = [event_id(i) for i in (10, 11, 12, 8, 7, 9, 13)]
RECAP_IDS = [event_id(i) for i in (15, 14, 16, 17)]
EXCLUDED_IDS = [event_id(i) for i in (18, 19, 20)]


def fetch_tab(client, tab: str) -> dict:
    response = client.get("/api/mini/events", params={"tab": tab, "page_size": 20})
    assert response.status_code == 200, response.text
    return response.json()


def ids_of(client, tab: str) -> list[str]:
    return [item["id"] for item in fetch_tab(client, tab)["items"]]


def item_by_id(client, tab: str, index: int) -> dict | None:
    for item in fetch_tab(client, tab)["items"]:
        if item["id"] == event_id(index):
            return item
    return None


def test_open_tab_ids_and_order(api) -> None:
    assert ids_of(api, "open") == OPEN_IDS


def test_upcoming_tab_ids_and_order(api) -> None:
    assert ids_of(api, "upcoming") == UPCOMING_IDS


def test_recap_tab_ids_and_order(api) -> None:
    assert ids_of(api, "recap") == RECAP_IDS


def test_signup_deadline_one_second_boundary(api) -> None:
    """Fixture 02 closes one second after now, fixture 07 one second before."""

    open_ids = ids_of(api, "open")
    upcoming_ids = ids_of(api, "upcoming")
    assert event_id(2) in open_ids, "signup_end = now + 1s must stay in open"
    assert event_id(7) not in open_ids, "signup_end = now - 1s must leave open"
    assert event_id(7) in upcoming_ids, "just-closed signup belongs to upcoming"
    assert event_id(2) not in upcoming_ids


def test_event_end_boundary_one_second_and_exact(api) -> None:
    """Fixture 14 ended one second ago, fixture 15 ends exactly at now."""

    recap_ids = ids_of(api, "recap")
    upcoming_ids = ids_of(api, "upcoming")
    assert event_id(14) in recap_ids
    assert event_id(15) in recap_ids
    assert event_id(14) not in upcoming_ids
    assert event_id(15) not in upcoming_ids


def test_event_start_boundary_is_ongoing_not_open(api) -> None:
    """Fixture 12 starts exactly at now: not open, but upcoming with badge ongoing."""

    open_ids = ids_of(api, "open")
    item = item_by_id(api, "upcoming", 12)
    assert event_id(12) not in open_ids
    assert item is not None
    assert item["badge"] == "ongoing"


def test_tabs_are_disjoint_and_cover_seventeen_events(api) -> None:
    open_ids = set(ids_of(api, "open"))
    upcoming_ids = set(ids_of(api, "upcoming"))
    recap_ids = set(ids_of(api, "recap"))
    assert len(open_ids) == 6
    assert len(upcoming_ids) == 7
    assert len(recap_ids) == 4
    assert not (open_ids & upcoming_ids)
    assert not (open_ids & recap_ids)
    assert not (upcoming_ids & recap_ids)
    assert len(open_ids | upcoming_ids | recap_ids) == 17


def test_unpublished_recap_pending_and_other_site_are_never_returned(api) -> None:
    returned = set()
    for tab in ("open", "upcoming", "recap"):
        returned |= set(ids_of(api, tab))
    for index in (18, 19, 20):
        assert event_id(index) not in returned


def test_soft_deleted_event_is_hidden(api, session, fixed_now) -> None:
    row = make_bulk_open_event(901, fixed_now)
    row.deleted_at = fixed_now.replace(tzinfo=None)
    session.add(row)
    session.commit()
    assert str(row.id) not in ids_of(api, "open")


def test_site_header_scopes_the_feed(api) -> None:
    other_site = "5c8e2b71-0f3a-4d69-95c2-7b1a8e4d2c60"
    response = api.get(
        "/api/mini/events",
        params={"tab": "open", "page_size": 20},
        headers={"x-site-id": other_site},
    )
    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [event_id(20)]


def test_ongoing_badges_only_apply_to_running_events(api) -> None:
    upcoming = {item["id"]: item for item in fetch_tab(api, "upcoming")["items"]}
    assert upcoming[event_id(10)]["badge"] == "ongoing"
    assert upcoming[event_id(11)]["badge"] == "ongoing"
    assert upcoming[event_id(7)]["badge"] is None
    assert upcoming[event_id(8)]["badge"] == "almost_full"


def test_signup_not_open_counts_as_upcoming(api) -> None:
    upcoming_ids = ids_of(api, "upcoming")
    assert event_id(9) in upcoming_ids
    assert event_id(13) in upcoming_ids


def test_unknown_tab_is_422(api) -> None:
    response = api.get("/api/mini/events", params={"tab": "past"})
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert any(entry["loc"][-1] == "tab" for entry in detail)


def test_missing_tab_is_422(api) -> None:
    response = api.get("/api/mini/events")
    assert response.status_code == 422
