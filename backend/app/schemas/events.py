"""
Public schemas for the Events and Ticket Availability APIs (Phase 5).

Design rules enforced here:
  - held, sold, and capacity are never serialised in any public response.
  - status and created_at are never serialised in any public response.
  - available_quantity is computed as capacity - held - sold.
  - is_available is True when available_quantity > 0.
"""

import uuid
from datetime import datetime
from typing import List

from pydantic import BaseModel, ConfigDict, Field, computed_field


class TicketTierResponse(BaseModel):
    """
    Public view of a single ticket tier.

    held, sold, and capacity are loaded from the ORM for computation but are
    excluded from all serialised output (Field(exclude=True)).  The two
    computed_field properties are what appear in the JSON response.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    price_paise: int

    # --- Internal fields: populated from ORM, excluded from JSON output ---
    capacity: int = Field(exclude=True)
    held: int = Field(exclude=True)
    sold: int = Field(exclude=True)

    # --- Computed public fields ---

    @computed_field  # type: ignore[misc]
    @property
    def available_quantity(self) -> int:
        """Remaining tickets: capacity − held − sold.  Exact remaining inventory."""
        return self.capacity - self.held - self.sold

    @computed_field  # type: ignore[misc]
    @property
    def is_available(self) -> bool:
        """True when at least one ticket is available for purchase."""
        return self.available_quantity > 0


class EventResponse(BaseModel):
    """
    Public view of a single published event.

    status and created_at are intentionally absent; ticket_tiers is the
    public name for the ORM relationship ticket_types.
    """

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: uuid.UUID
    title: str
    city: str
    venue: str
    starts_at: datetime
    description: str
    # validation_alias reads Event.ticket_types from the ORM;
    # serialised output uses the field name ticket_tiers.
    ticket_tiers: List[TicketTierResponse] = Field(validation_alias="ticket_types")


class EventListResponse(BaseModel):
    """Paginated envelope for the GET /events list endpoint."""

    total: int
    limit: int
    offset: int
    items: List[EventResponse]
