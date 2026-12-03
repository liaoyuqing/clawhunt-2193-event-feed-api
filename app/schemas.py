"""Pydantic response models for the mini-program event feed."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_serializer

from app.clock import to_iso_z

Tab = Literal["open", "upcoming", "recap"]
EventType = Literal["salon", "roadshow", "visit", "training", "networking"]
AccessLevel = Literal["public", "members_only", "closed_door"]
Badge = Literal["almost_full", "ongoing", "new"]


class EventItem(BaseModel):
    """One waterfall card. Contact fields are intentionally not modelled."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    title: str = Field(min_length=1, max_length=200)
    # Blank when the stored URL is not a relative media path or an allow-listed host.
    cover_url: str = Field(default="", max_length=500)
    cover_w: int = Field(gt=0, le=10000)
    cover_h: int = Field(gt=0, le=10000)
    start_at: AwareDatetime
    end_at: AwareDatetime
    venue_name: str = Field(min_length=1, max_length=100)
    event_type: EventType
    access_level: AccessLevel
    remaining: int | None = Field(default=None, ge=0)
    waitlist_count: int = Field(ge=0)
    badge: Badge | None = None
    locked: bool

    @field_serializer("start_at", "end_at")
    def _serialize_timestamp(self, value: datetime) -> str:
        return to_iso_z(value)


class EventListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[EventItem]
    next_cursor: str | None = None


class ErrorDetail(BaseModel):
    type: str
    loc: list[str | int]
    msg: str
    input: object | None = None


class ValidationErrorResponse(BaseModel):
    detail: list[ErrorDetail]
