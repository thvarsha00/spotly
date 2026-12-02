"""Schemas for a customer's booking and hold history."""
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class HoldHistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ticket_type_id: uuid.UUID
    ticket_type_name: str
    event_id: uuid.UUID
    event_title: str
    qty: int
    status: str
    expires_at: datetime
    created_at: datetime
    closed_at: datetime | None


class BookingHistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hold_id: uuid.UUID
    ticket_type_id: uuid.UUID
    ticket_type_name: str
    event_id: uuid.UUID
    event_title: str
    ticket_price_paise: int
    event_city: str
    event_venue: str
    event_starts_at: datetime
    qty: int
    status: Literal["confirmed", "cancelled"]
    created_at: datetime
    cancelled_at: datetime | None


class MyBookingsResponse(BaseModel):
    holds: list[HoldHistoryItem]
    bookings: list[BookingHistoryItem]


class BookingCancellationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hold_id: uuid.UUID
    ticket_type_id: uuid.UUID
    qty: int
    status: Literal["cancelled"]
    created_at: datetime
    cancelled_at: datetime
