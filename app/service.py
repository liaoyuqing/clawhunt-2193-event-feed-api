"""Keyset-paginated feed queries over the events table."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clock import as_naive_utc, as_utc
from app.cursor import CursorPosition, encode_cursor
from app.models import Event
from app.tabs import keyset_predicate, sort_clause, tab_predicate
from app.views import SORT_KEY_ATTRS


@dataclass(frozen=True)
class Page:
    rows: list[Event]
    next_cursor: str | None


class EventFeedService:
    def __init__(self, session: Session, now: datetime) -> None:
        self._session = session
        self._now = now

    def list_events(
        self,
        *,
        site_id: uuid.UUID,
        tab: str,
        event_types: list[str] | None,
        position: CursorPosition | None,
        page_size: int,
    ) -> Page:
        now = as_naive_utc(self._now)
        stmt = select(Event).where(
            Event.site_id == site_id,
            Event.status == "published",
            Event.deleted_at.is_(None),
            tab_predicate(tab, now),
        )
        if event_types:
            stmt = stmt.where(Event.event_type.in_(event_types))
        if position is not None:
            stmt = stmt.where(
                keyset_predicate(tab, as_naive_utc(position.sort_key), position.event_id)
            )
        stmt = stmt.order_by(*sort_clause(tab)).limit(page_size + 1)
        fetched = list(self._session.scalars(stmt))
        has_more = len(fetched) > page_size
        rows = fetched[:page_size]
        next_cursor = None
        if has_more and rows:
            last = rows[-1]
            sort_key = as_utc(getattr(last, SORT_KEY_ATTRS[tab]))
            next_cursor = encode_cursor(tab, sort_key, last.id)
        return Page(rows=rows, next_cursor=next_cursor)
