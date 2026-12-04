"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from fastapi import FastAPI

from app import __version__
from app.clock import utc_now
from app.config import Settings, load_settings, require_postgres_url
from app.db import make_engine, make_session_factory
from app.routers import mini_events


def create_app(
    database_url: str | None = None,
    now_provider: Callable[[], datetime] | None = None,
    trust_identity_headers: bool | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    """Build the ASGI application; PostgreSQL is the only supported database."""

    settings = settings or load_settings()
    url = require_postgres_url(database_url or settings.database_url, "MINI_EVENTS_DATABASE_URL")
    engine = make_engine(url)
    app = FastAPI(
        title="Member Space Mini Program - Event Feed API",
        version=__version__,
        description="Waterfall activity feed with three tabs, type filter and keyset pagination.",
    )
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.state.now_provider = now_provider or utc_now
    app.state.default_site_id = settings.default_site_id
    app.state.trust_identity_headers = (
        settings.trust_identity_headers if trust_identity_headers is None else trust_identity_headers
    )
    app.state.media_hosts = settings.media_hosts
    app.include_router(mini_events.router)

    @app.get("/healthz", tags=["ops"])
    def healthz() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    return app
