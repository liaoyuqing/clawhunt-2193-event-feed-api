"""Proves the checks are not vacuous: planted defects are detected."""

from __future__ import annotations

import uuid

import pytest

from app.cursor import InvalidCursor, decode_cursor
from app.tabs import tab_predicate
from tests.support import assert_no_contact_keys, contact_keys_in


def test_contact_scanner_fails_on_a_leaky_payload() -> None:
    leaky = {"items": [{"phone": "000-0000-0000", "venue_name": "一层多功能厅"}]}
    with pytest.raises(AssertionError):
        assert_no_contact_keys(leaky)
    assert contact_keys_in(leaky) == {"phone"}


def test_contact_scanner_fails_on_nested_leak() -> None:
    leaky = {"items": [{"meta": {"organizer_email": "demo@example.invalid"}}]}
    with pytest.raises(AssertionError):
        assert_no_contact_keys(leaky)


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "!!!!",
        "e30",
        "A" * 600,
    ],
)
def test_cursor_decoder_rejects_broken_input(raw: str) -> None:
    with pytest.raises(InvalidCursor):
        decode_cursor(raw, "open")


def test_cursor_decoder_rejects_wrong_tab() -> None:
    from datetime import datetime, timezone

    from app.cursor import encode_cursor

    token = encode_cursor(
        "open",
        datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc),
        uuid.UUID("21930000-0000-4000-8000-000000000001"),
    )
    with pytest.raises(InvalidCursor):
        decode_cursor(token, "recap")


def test_tab_predicate_rejects_unknown_tab() -> None:
    from datetime import datetime, timezone

    with pytest.raises(ValueError):
        tab_predicate("past", datetime(2026, 11, 20, tzinfo=timezone.utc))
