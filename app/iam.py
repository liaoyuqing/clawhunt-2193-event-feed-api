"""S2-IAM integration stub.

The real identity service is a separate order. A small header-based stub stands
in for it: X-Mini-Subject, X-Mini-Verified and X-Mini-Membership. README names
this module as the integration point to replace.
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request

from app.config import load_settings


@dataclass(frozen=True)
class Viewer:
    subject: str | None
    authenticated: bool
    membership_active: bool

    def can_unlock(self, access_level: str) -> bool:
        if access_level == "public":
            return True
        if access_level == "members_only":
            return self.authenticated and self.membership_active
        return False


def _truthy(raw: str | None) -> bool:
    return raw is not None and raw.strip().lower() in {"1", "true", "yes", "active"}


def get_viewer(request: Request) -> Viewer:
    headers = request.headers
    subject = headers.get("x-mini-subject")
    return Viewer(
        subject=subject,
        authenticated=bool(subject) and _truthy(headers.get("x-mini-verified")),
        membership_active=_truthy(headers.get("x-mini-membership")),
    )


def get_site_id(request: Request) -> str:
    provided = request.headers.get("x-site-id")
    if provided:
        return provided.strip()
    return request.app.state.default_site_id or load_settings().default_site_id
