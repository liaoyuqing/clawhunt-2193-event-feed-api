"""Response contract, badge and lock rules, and the exported OpenAPI document."""

from __future__ import annotations

import re

import pytest
from pydantic import ValidationError

from app.config import PAGE_SIZE_DEFAULT, PAGE_SIZE_MAX
from app.schemas import EventListResponse
from tests.support import event_id

ISO_Z = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def fetch(client, tab: str, page_size: int = 20) -> dict:
    response = client.get("/api/mini/events", params={"tab": tab, "page_size": page_size})
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize("tab", ["open", "upcoming", "recap"])
def test_response_validates_against_the_pydantic_model(api, tab) -> None:
    parsed = EventListResponse.model_validate(fetch(api, tab))
    assert parsed.items
    assert all(item.start_at.tzinfo is not None for item in parsed.items)


def test_remaining_is_absent_for_recap_only(api) -> None:
    for item in fetch(api, "recap")["items"]:
        assert "remaining" not in item
    for tab in ("open", "upcoming"):
        for item in fetch(api, tab)["items"]:
            assert isinstance(item["remaining"], int)
            assert item["remaining"] >= 0


def test_cover_dimensions_support_a_waterfall(api) -> None:
    for tab in ("open", "upcoming", "recap"):
        for item in fetch(api, tab)["items"]:
            assert item["cover_w"] > 0 and item["cover_h"] > 0
            assert item["cover_w"] <= 10000 and item["cover_h"] <= 10000


def test_timestamps_are_iso_utc_with_z(api) -> None:
    for item in fetch(api, "open")["items"]:
        assert ISO_Z.match(item["start_at"]), item["start_at"]
        assert ISO_Z.match(item["end_at"]), item["end_at"]


def test_anonymous_viewer_sees_locked_flags(api) -> None:
    open_items = {item["id"]: item for item in fetch(api, "open")["items"]}
    assert open_items[event_id(2)]["locked"] is True  # members_only
    assert open_items[event_id(3)]["locked"] is True  # closed_door
    assert open_items[event_id(1)]["locked"] is False  # public
    recap_items = {item["id"]: item for item in fetch(api, "recap")["items"]}
    assert recap_items[event_id(16)]["locked"] is True  # members_only
    assert recap_items[event_id(17)]["locked"] is False


def test_verified_member_unlocks_members_only_but_not_closed_door(api) -> None:
    headers = {
        "x-mini-subject": "11111111-1111-4111-8111-111111111111",
        "x-mini-verified": "true",
        "x-mini-membership": "active",
    }
    response = api.get("/api/mini/events", params={"tab": "open", "page_size": 20}, headers=headers)
    items = {item["id"]: item for item in response.json()["items"]}
    assert items[event_id(2)]["locked"] is False
    assert items[event_id(5)]["locked"] is False
    assert items[event_id(3)]["locked"] is True


def test_badges(api) -> None:
    open_items = {item["id"]: item for item in fetch(api, "open")["items"]}
    assert open_items[event_id(2)]["badge"] == "almost_full"
    assert open_items[event_id(3)]["badge"] == "new"
    assert open_items[event_id(1)]["badge"] is None
    upcoming_items = {item["id"]: item for item in fetch(api, "upcoming")["items"]}
    assert upcoming_items[event_id(8)]["badge"] == "almost_full"
    assert upcoming_items[event_id(9)]["badge"] == "new"
    assert upcoming_items[event_id(13)]["badge"] is None
    assert all(item["badge"] is None for item in fetch(api, "recap")["items"])


def test_remaining_equals_capacity_minus_confirmed(api) -> None:
    open_items = {item["id"]: item for item in fetch(api, "open")["items"]}
    assert open_items[event_id(2)]["remaining"] == 5
    assert open_items[event_id(1)]["remaining"] == 28
    assert open_items[event_id(6)]["remaining"] == 20


def test_extra_keys_are_forbidden_by_the_model(api) -> None:
    body = fetch(api, "open")
    body["items"][0]["phone"] = "000-0000-0000"
    with pytest.raises(ValidationError):
        EventListResponse.model_validate(body)


def test_openapi_describes_the_endpoint(api) -> None:
    spec = api.get("/openapi.json").json()
    path = spec["paths"]["/api/mini/events"]["get"]
    params = {entry["name"]: entry for entry in path["parameters"]}
    assert params["tab"]["required"] is True
    assert params["tab"]["schema"]["enum"] == ["open", "upcoming", "recap"]
    assert params["page_size"]["schema"]["default"] == PAGE_SIZE_DEFAULT
    assert "422" in path["responses"]
    schemas = spec["components"]["schemas"]
    assert "EventItem" in schemas
    assert "remaining" in schemas["EventItem"]["properties"]
    assert not {"phone", "mobile", "email", "wechat"} & set(schemas["EventItem"]["properties"])


def test_constants_match_the_specification() -> None:
    assert PAGE_SIZE_DEFAULT == 10
    assert PAGE_SIZE_MAX == 20


def test_identity_headers_are_ignored_unless_trusted(engine, session, fixed_now) -> None:
    """Default deployment must not let a client spoof membership or the site scope."""

    from fastapi.testclient import TestClient

    from app.db import make_session_factory
    from app.main import create_app

    app = create_app(
        database_url="sqlite+pysqlite:///:memory:",
        now_provider=lambda: fixed_now,
        trust_identity_headers=False,
    )
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    with TestClient(app) as client:
        spoofed = client.get(
            "/api/mini/events",
            params={"tab": "open", "page_size": 20},
            headers={
                "X-Mini-Subject": "spoofed",
                "X-Mini-Verified": "1",
                "X-Mini-Membership": "1",
                "X-Site-Id": "5c8e2b71-0f3a-4d69-95c2-7b1a8e4d2c60",
            },
        )
        assert spoofed.status_code == 200
        items = spoofed.json()["items"]
    assert len(items) == 6
    member_only = next(item for item in items if item["id"] == event_id(5))
    assert member_only["locked"] is True


def test_cover_url_only_keeps_relative_paths_and_allow_listed_hosts() -> None:
    from app.views import safe_cover_url

    hosts = ("cdn.example.invalid",)
    assert safe_cover_url("/media/covers/a.jpg", hosts) == "/media/covers/a.jpg"
    assert safe_cover_url("https://cdn.example.invalid/a.jpg", hosts) == "https://cdn.example.invalid/a.jpg"
    assert safe_cover_url("https://evil.example/a.jpg", hosts) == ""
    assert safe_cover_url("//evil.example/a.jpg", hosts) == ""
    assert safe_cover_url("javascript:alert(1)", hosts) == ""
    assert safe_cover_url("https://cdn.example.invalid/a.jpg", ()) == ""


def test_untrusted_cover_url_is_blanked_in_the_response(engine, session, fixed_now) -> None:
    from fastapi.testclient import TestClient

    from app.db import make_session_factory
    from app.main import create_app
    from app.seed import make_bulk_open_event

    row = make_bulk_open_event(901, fixed_now)
    row.cover_url = "https://evil.example/tracker.jpg"
    session.add(row)
    session.commit()
    app = create_app(
        database_url="sqlite+pysqlite:///:memory:",
        now_provider=lambda: fixed_now,
        trust_identity_headers=False,
    )
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    with TestClient(app) as client:
        response = client.get("/api/mini/events", params={"tab": "open", "page_size": 20})
        assert response.status_code == 200
        body = response.json()
    found = [item for item in body["items"] if item["id"] == str(row.id)]
    assert found and found[0]["cover_url"] == ""

