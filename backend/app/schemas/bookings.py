"""Pydantic schemas for booking confirmation."""
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class BookingConfirmRequest(BaseModel):
    """Request body for POST /bookings/confirm."""

    model_config = ConfigDict(extra="forbid")

    hold_id: uuid.UUID


class BookingResponse(BaseModel):
    """Public booking confirmation response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hold_id: uuid.UUID
    ticket_type_id: uuid.UUID
    qty: int
    status: Literal["confirmed"]
    created_at: datetime
