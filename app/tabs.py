"""Tab membership rules and per-tab ordering keys."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import ColumnElement, and_, not_

from app.models import Event

SORT_COLUMNS = {
    "open": Event.signup_end_at,
    "upcoming": Event.start_at,
    "recap": Event.end_at,
}


def open_window(now: datetime) -> ColumnElement[bool]:
    return and_(
        Event.signup_start_at <= now,
        Event.signup_end_at > now,
        Event.start_at > now,
    )


def tab_predicate(tab: str, now: datetime) -> ColumnElement[bool]:
    if tab == "open":
        return open_window(now)
    if tab == "upcoming":
        return and_(Event.end_at > now, not_(open_window(now)))
    if tab == "recap":
        return and_(Event.end_at <= now, Event.recap_status == "published")
    raise ValueError(f"unknown tab: {tab}")


def is_descending(tab: str) -> bool:
    return tab == "recap"


def keyset_predicate(tab: str, sort_key: datetime, event_id: object) -> ColumnElement[bool]:
    column = SORT_COLUMNS[tab]
    if is_descending(tab):
        return (column < sort_key) | and_(column == sort_key, Event.id < event_id)
    return (column > sort_key) | and_(column == sort_key, Event.id > event_id)


def sort_clause(tab: str) -> tuple[ColumnElement[object], ColumnElement[object]]:
    column = SORT_COLUMNS[tab]
    if is_descending(tab):
        return column.desc(), Event.id.desc()
    return column.asc(), Event.id.asc()
