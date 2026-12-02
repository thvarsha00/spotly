"""
Pydantic schemas for events, moderation, and ticket availability.

Public responses deliberately exclude moderation metadata and internal
inventory counters. Organizer/admin responses expose moderation status.
"""

import uuid
from datetime import datetime, timezone
from typing import List, Literal, Optional

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    field_validator,
)


class TicketTierResponse(BaseModel):
    """Public view of a ticket tier."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    price_paise: int

    capacity: int = Field(exclude=True)
    held: int = Field(exclude=True)
    sold: int = Field(exclude=True)

    @computed_field
    @property
    def available_quantity(self) -> int:
        return self.capacity - self.held - self.sold

    @computed_field
    @property
    def is_available(self) -> bool:
        return self.available_quantity > 0


class EventResponse(BaseModel):
    """Public view of a published event."""

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )

    id: uuid.UUID
    title: str
    city: str
    venue: str
    starts_at: datetime
    description: str
    category: str

    ticket_tiers: List[TicketTierResponse] = Field(
        validation_alias="ticket_types"
    )


class EventListResponse(BaseModel):
    """Paginated public event list."""

    total: int
    limit: int
    offset: int
    items: List[EventResponse]


class OrganizerEventResponse(EventResponse):
    """Event view available to its organizer and administrators."""

    status: Literal[
        "draft",
        "pending_review",
        "published",
        "rejected",
    ]
    submitted_at: Optional[datetime] = None
    reviewed_at: Optional[datetime] = None
    review_note: Optional[str] = None
    created_at: datetime


class OrganizerEventListResponse(BaseModel):
    """Paginated list of an organizer's events."""

    total: int
    limit: int
    offset: int
    items: List[OrganizerEventResponse]


class AdminEventResponse(OrganizerEventResponse):
    """Moderation view with the organizer's email address."""

    organizer_email: Optional[str] = None


class AdminEventListResponse(BaseModel):
    """Paginated event moderation queue."""

    total: int
    limit: int
    offset: int
    items: List[AdminEventResponse]


class EventReviewRequest(BaseModel):
    """Admin decision for a submitted event."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    decision: Literal["approved", "rejected"]
    review_note: Optional[str] = Field(
        default=None,
        max_length=2000,
    )

    @field_validator("review_note")
    @classmethod
    def normalize_review_note(
        cls,
        value: Optional[str],
    ) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        return value or None


class TicketTierCreateRequest(BaseModel):
    """Request schema for the initial ticket tier."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    name: str = Field(
        min_length=1,
        max_length=100,
    )

    price_paise: int = Field(
        strict=True,
        ge=0,
        le=2_147_483_647,
    )

    capacity: int = Field(
        strict=True,
        gt=0,
        le=2_147_483_647,
    )


class EventCreateRequest(BaseModel):
    """Request schema for creating a draft event."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    title: str = Field(
        min_length=1,
        max_length=255,
    )

    city: str = Field(
        min_length=1,
        max_length=100,
    )

    venue: str = Field(
        min_length=1,
        max_length=255,
    )

    starts_at: datetime

    description: str = Field(
        min_length=1,
        max_length=5000,
    )

    ticket_tier: TicketTierCreateRequest

    @field_validator("starts_at")
    @classmethod
    def validate_starts_at(cls, value: datetime) -> datetime:
        """Require a timezone-aware future event start time."""

        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(
                "Event start time must include a timezone."
            )

        if value <= datetime.now(timezone.utc):
            raise ValueError(
                "Event start time must be in the future."
            )

        return value
