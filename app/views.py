"""Row-to-card projection: the single place that decides what leaves the API."""

from __future__ import annotations

from datetime import datetime, timedelta
from urllib.parse import urlparse

from app.clock import as_utc
from app.config import ALMOST_FULL_THRESHOLD, NEW_BADGE_HOURS
from app.iam import Viewer
from app.models import Event
from app.schemas import EventItem

SORT_KEY_ATTRS = {
    "open": "signup_end_at",
    "upcoming": "start_at",
    "recap": "end_at",
}


def remaining_of(row: Event) -> int:
    return max(row.capacity - row.confirmed_count, 0)


def badge_of(row: Event, tab: str, now: datetime) -> str | None:
    """Single badge per card; precedence ongoing > almost_full > new."""

    start_at = as_utc(row.start_at)
    end_at = as_utc(row.end_at)
    if tab == "upcoming" and start_at <= now < end_at:
        return "ongoing"
    if tab != "recap" and remaining_of(row) <= ALMOST_FULL_THRESHOLD:
        return "almost_full"
    if as_utc(row.published_at) > now - timedelta(hours=NEW_BADGE_HOURS):
        return "new"
    return None


def safe_cover_url(url: str, media_hosts: tuple[str, ...] = ()) -> str:
    """Only relative media paths or https URLs on an allow-listed host leave the API."""

    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme == "" and parsed.netloc == "" and url.startswith("/") and not url.startswith("//"):
        return url
    if parsed.scheme == "https" and parsed.hostname and parsed.hostname.lower() in media_hosts:
        return url
    return ""


def build_item(
    row: Event, tab: str, viewer: Viewer, now: datetime, media_hosts: tuple[str, ...] = ()
) -> EventItem:
    return EventItem(
        id=row.id,
        title=row.title,
        cover_url=safe_cover_url(row.cover_url, media_hosts),
        cover_w=row.cover_w,
        cover_h=row.cover_h,
        start_at=as_utc(row.start_at),
        end_at=as_utc(row.end_at),
        venue_name=row.venue_name,
        event_type=row.event_type,  # type: ignore[arg-type]
        access_level=row.access_level,  # type: ignore[arg-type]
        remaining=None if tab == "recap" else remaining_of(row),
        waitlist_count=row.waitlist_count,
        badge=badge_of(row, tab, now),  # type: ignore[arg-type]
        locked=not viewer.can_unlock(row.access_level),
    )


def item_payload(
    row: Event,
    tab: str,
    viewer: Viewer,
    now: datetime,
    media_hosts: tuple[str, ...] = (),
) -> dict[str, object]:
    payload = build_item(row, tab, viewer, now, media_hosts).model_dump(mode="json")
    if tab == "recap":
        payload.pop("remaining", None)
    return payload
