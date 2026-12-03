"""Pytest plugin that injects defects on demand (used only by the negative control)."""

from __future__ import annotations

import os


def pytest_configure(config) -> None:  # noqa: ANN001
    mode = os.environ.get("MUTATION_MODE", "").strip()
    if mode == "contact_leak":
        import app.routers.mini_events as router
        import app.views as views

        original = views.item_payload

        def leaky(row, tab, viewer, now):  # noqa: ANN001, ANN202
            payload = original(row, tab, viewer, now)
            payload["phone"] = row.organizer_phone
            return payload

        views.item_payload = leaky
        router.item_payload = leaky
    elif mode == "recap_strict":
        from sqlalchemy import and_, not_

        import app.service as service
        import app.tabs as tabs
        from app.models import Event

        def mutated_predicate(tab: str, now):  # noqa: ANN001, ANN202
            if tab == "open":
                return tabs.open_window(now)
            if tab == "upcoming":
                return and_(Event.end_at > now, not_(tabs.open_window(now)))
            if tab == "recap":
                return and_(Event.end_at < now, Event.recap_status == "published")
            raise ValueError("unknown tab: " + tab)

        tabs.tab_predicate = mutated_predicate
        service.tab_predicate = mutated_predicate
