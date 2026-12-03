"""Opaque keyset cursor: base64url of a compact JSON tuple (tab, sort key, id)."""

from __future__ import annotations

import base64
import binascii
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from app.config import CURSOR_MAX_ENCODED_LENGTH

CURSOR_VERSION = 1
MIN_EPOCH_MICROS = 0
MAX_EPOCH_MICROS = 4102444800 * 1_000_000  # year 2100


class InvalidCursor(ValueError):
    """Raised when a cursor cannot be decoded or does not belong to this tab."""


@dataclass(frozen=True)
class CursorPosition:
    tab: str
    sort_key: datetime
    event_id: uuid.UUID


def _epoch_micros(value: datetime) -> int:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return int(value.timestamp() * 1_000_000)


def encode_cursor(tab: str, sort_key: datetime, event_id: uuid.UUID) -> str:
    payload = {
        "i": str(event_id),
        "k": _epoch_micros(sort_key),
        "t": tab,
        "v": CURSOR_VERSION,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(raw: str, expected_tab: str) -> CursorPosition:
    if not isinstance(raw, str) or not raw.strip():
        raise InvalidCursor("cursor is empty")
    if len(raw) > CURSOR_MAX_ENCODED_LENGTH:
        raise InvalidCursor("cursor is too long")
    padded = raw + "=" * (-len(raw) % 4)
    try:
        decoded = base64.urlsafe_b64decode(padded.encode("ascii"))
    except (binascii.Error, UnicodeEncodeError, ValueError) as exc:
        raise InvalidCursor("cursor is not valid base64url") from exc
    try:
        data = json.loads(decoded.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InvalidCursor("cursor payload is not JSON") from exc
    if not isinstance(data, dict) or set(data) != {"i", "k", "t", "v"}:
        raise InvalidCursor("cursor payload has unexpected fields")
    if data["v"] != CURSOR_VERSION:
        raise InvalidCursor("unsupported cursor version")
    if data["t"] != expected_tab:
        raise InvalidCursor("cursor was issued for a different tab")
    key = data["k"]
    if not isinstance(key, int) or isinstance(key, bool):
        raise InvalidCursor("cursor sort key is not an integer")
    if key < MIN_EPOCH_MICROS or key > MAX_EPOCH_MICROS:
        raise InvalidCursor("cursor sort key is out of range")
    try:
        event_id = uuid.UUID(str(data["i"]))
    except (ValueError, AttributeError, TypeError) as exc:
        raise InvalidCursor("cursor id is not a UUID") from exc
    return CursorPosition(
        tab=expected_tab,
        sort_key=datetime.fromtimestamp(key / 1_000_000, tz=timezone.utc),
        event_id=event_id,
    )
