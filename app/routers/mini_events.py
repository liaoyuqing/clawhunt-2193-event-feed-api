"""GET /api/mini/events."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from app.config import EVENT_TYPES, PAGE_SIZE_DEFAULT, PAGE_SIZE_MAX
from app.cursor import InvalidCursor, decode_cursor
from app.db import get_session
from app.iam import Viewer, get_site_id, get_viewer
from app.schemas import EventListResponse, Tab, ValidationErrorResponse
from app.service import EventFeedService
from app.views import item_payload

router = APIRouter(prefix="/api/mini", tags=["mini-events"])


def parse_types(raw: str | None) -> list[str] | None:
    """Comma-separated filter; empty or absent means all types; unknown value is 422."""

    if raw is None or raw.strip() == "":
        return None
    parts = [part.strip() for part in raw.split(",")]
    selected = [part for part in parts if part]
    invalid = [part for part in selected if part not in EVENT_TYPES]
    if invalid:
        raise HTTPException(
            status_code=422,
            detail=[
                {
                    "type": "value_error.event_type",
                    "loc": ["query", "types"],
                    "msg": "unknown event type: " + ", ".join(sorted(set(invalid))),
                    "input": raw,
                }
            ],
        )
    if not selected:
        return None
    ordered: list[str] = []
    for part in selected:
        if part not in ordered:
            ordered.append(part)
    return ordered


def _request_now(request: Request) -> datetime:
    return request.app.state.now_provider()


@router.get(
    "/events",
    response_model=EventListResponse,
    summary="Activity waterfall feed for the mini program",
    response_description="One page of cards plus the opaque next cursor",
    responses={422: {"model": ValidationErrorResponse, "description": "Invalid parameter"}},
)
def list_events(
    request: Request,
    tab: Tab = Query(..., description="open | upcoming | recap"),
    types: str | None = Query(
        None, description="Comma-separated event types; empty means all"
    ),
    cursor: str | None = Query(None, description="Opaque cursor returned by the previous page"),
    page_size: int = Query(PAGE_SIZE_DEFAULT, ge=1, description="Page size, capped at 20"),
    session=Depends(get_session),
    viewer: Viewer = Depends(get_viewer),
    site: str = Depends(get_site_id),
) -> JSONResponse:
    selected_types = parse_types(types)
    effective_size = min(page_size, PAGE_SIZE_MAX)
    try:
        site_id = uuid.UUID(site)
    except (ValueError, AttributeError) as exc:
        raise HTTPException(
            status_code=422,
            detail=[
                {
                    "type": "value_error.site_id",
                    "loc": ["header", "x-site-id"],
                    "msg": "site id must be a UUID",
                    "input": site,
                }
            ],
        ) from exc
    try:
        position = decode_cursor(cursor, tab) if cursor else None
    except InvalidCursor as exc:
        raise HTTPException(
            status_code=422,
            detail=[
                {
                    "type": "value_error.cursor",
                    "loc": ["query", "cursor"],
                    "msg": str(exc),
                    "input": cursor,
                }
            ],
        ) from exc
    page = EventFeedService(session, _request_now(request)).list_events(
        site_id=site_id,
        tab=tab,
        event_types=selected_types,
        position=position,
        page_size=effective_size,
    )
    body = {
        "items": [
            item_payload(row, tab, viewer, _request_now(request), request.app.state.media_hosts)
            for row in page.rows
        ],
        "next_cursor": page.next_cursor,
    }
    return JSONResponse(content=body)
