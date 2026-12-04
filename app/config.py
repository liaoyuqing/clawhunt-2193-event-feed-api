"""Runtime configuration read from environment variables only."""

from __future__ import annotations

import os
from dataclasses import dataclass

PAGE_SIZE_DEFAULT = 10
PAGE_SIZE_MAX = 20
CURSOR_MAX_ENCODED_LENGTH = 512
NEW_BADGE_HOURS = 72
ALMOST_FULL_THRESHOLD = 5

TABS = ("open", "upcoming", "recap")
EVENT_TYPES = ("salon", "roadshow", "visit", "training", "networking")
ACCESS_LEVELS = ("public", "members_only", "closed_door")
BADGES = ("almost_full", "ongoing", "new")

DEFAULT_SITE_ID = "3f6c1a52-9d4e-4f2b-8c11-6a7d5e9b0a21"
POSTGRES_SCHEMES = ("postgresql", "postgresql+psycopg")
DATABASE_URL_EXAMPLE = "postgresql+psycopg://<user>:<password>@<host>:<port>/<database>"
TRUST_IDENTITY_HEADERS_DEFAULT = False
MEDIA_HOSTS_DEFAULT: tuple[str, ...] = ()


@dataclass(frozen=True)
class Settings:
    """Deployment settings; every value comes from an environment variable."""

    database_url: str | None = None
    default_site_id: str = DEFAULT_SITE_ID
    trust_identity_headers: bool = TRUST_IDENTITY_HEADERS_DEFAULT
    media_hosts: tuple[str, ...] = MEDIA_HOSTS_DEFAULT


def require_postgres_url(raw: str | None, variable: str) -> str:
    """Return a PostgreSQL URL or stop with an explicit message.

    The service targets PostgreSQL 16 only. There is deliberately no embedded or
    file based fallback database: an unset or non-PostgreSQL URL is a deployment
    error, never something to paper over with a different engine.
    """

    value = (raw or "").strip()
    if not value:
        raise RuntimeError(
            variable + " is not set. This service runs on PostgreSQL 16 only and has no "
            "fallback database. Set it to a PostgreSQL URL, for example: " + DATABASE_URL_EXAMPLE
        )
    scheme = value.split(":", 1)[0].strip().lower()
    if scheme not in POSTGRES_SCHEMES:
        raise RuntimeError(
            variable + " must be a PostgreSQL URL (" + DATABASE_URL_EXAMPLE + "); got scheme "
            + repr(scheme) + "."
        )
    return value


def load_settings() -> Settings:
    raw_trust = os.environ.get("MINI_EVENTS_TRUST_IDENTITY_HEADERS", "")
    raw_hosts = os.environ.get("MINI_EVENTS_MEDIA_HOSTS", "")
    database_url = os.environ.get("MINI_EVENTS_DATABASE_URL", "").strip()
    return Settings(
        database_url=database_url or None,
        default_site_id=os.environ.get("MINI_EVENTS_SITE_ID", DEFAULT_SITE_ID),
        trust_identity_headers=raw_trust.strip().lower() in {"1", "true", "yes"},
        media_hosts=tuple(
            part.strip().lower() for part in raw_hosts.split(",") if part.strip()
        ),
    )
