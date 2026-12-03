"""AC3: comma-separated type filter and the 20-row page cap."""

from __future__ import annotations

import pytest

from tests.support import event_id, make_bulk_open_event


def query(client, **params):
    return client.get("/api/mini/events", params=params)


def test_types_salon_and_visit_only_return_those_two(api) -> None:
    body = query(api, tab="open", types="salon,visit", page_size=20).json()
    assert [item["id"] for item in body["items"]] == [event_id(4), event_id(6), event_id(1)]
    assert {item["event_type"] for item in body["items"]} == {"salon", "visit"}


def test_types_filter_is_applied_on_every_tab(api) -> None:
    upcoming = query(api, tab="upcoming", types="training", page_size=20).json()
    assert [item["id"] for item in upcoming["items"]] == [event_id(9), event_id(13)]
    recap = query(api, tab="recap", types="salon,visit", page_size=20).json()
    assert [item["id"] for item in recap["items"]] == [event_id(15), event_id(16), event_id(17)]


def test_empty_types_means_all(api) -> None:
    everything = query(api, tab="open", page_size=20).json()
    blank = query(api, tab="open", types="", page_size=20).json()
    assert [item["id"] for item in blank["items"]] == [item["id"] for item in everything["items"]]


def test_whitespace_and_duplicates_are_tolerated(api) -> None:
    body = query(api, tab="open", types=" salon , visit ,salon ", page_size=20).json()
    assert [item["id"] for item in body["items"]] == [event_id(4), event_id(6), event_id(1)]


def test_unknown_type_is_422_with_field_pointer(api) -> None:
    response = query(api, tab="open", types="salon,concert")
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail[0]["loc"] == ["query", "types"]
    assert "concert" in detail[0]["msg"]
    assert detail[0]["input"] == "salon,concert"


def test_every_documented_type_is_accepted(api) -> None:
    for event_type in ("salon", "roadshow", "visit", "training", "networking"):
        response = query(api, tab="open", types=event_type)
        assert response.status_code == 200
        assert all(item["event_type"] == event_type for item in response.json()["items"])


def test_types_and_page_size_fifty_together(api, session, fixed_now) -> None:
    for index in range(1, 26):
        row = make_bulk_open_event(index, fixed_now)
        row.event_type = "visit"
        session.add(row)
    session.commit()
    response = query(api, tab="open", types="salon,visit", page_size=50)
    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 20
    assert {item["event_type"] for item in items} <= {"salon", "visit"}
