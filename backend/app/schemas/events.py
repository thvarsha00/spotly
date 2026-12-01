"""
Pydantic schemas for Events and Ticket Availability.

Public response rules:
  - held, sold, and capacity are never serialized directly.
  - status and created_at are not exposed in public event responses.
  - available_quantity is computed as capacity - held - sold.
  - is_available is True when available_quantity > 0.
"""

import uuid
from datetime import datetime, timezone
from typing import List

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

    # Internal fields used for calculations, never serialized.
    capacity: int = Field(exclude=True)
    held: int = Field(exclude=True)
    sold: int = Field(exclude=True)

    @computed_field
    @property
    def available_quantity(self) -> int:
        """Calculate the remaining ticket inventory."""

        return self.capacity - self.held - self.sold

    @computed_field
    @property
    def is_available(self) -> bool:
        """Return whether at least one ticket is available."""

        return self.available_quantity > 0


class EventResponse(BaseModel):
    """Public view of an event."""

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
    """Paginated response for GET /events."""

    total: int
    limit: int
    offset: int
    items: List[EventResponse]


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
