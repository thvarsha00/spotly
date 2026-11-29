"""Pydantic schemas for ticket holds (Phase 8A)."""
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, StrictInt


class HoldCreate(BaseModel):
    """Request body for POST /holds.

    StrictInt rejects booleans, floats and numeric strings.
    extra="forbid" rejects user_id, status, expires_at and any other field.
    """

    model_config = ConfigDict(extra="forbid")

    ticket_type_id: uuid.UUID
    qty: StrictInt = Field(ge=1, le=10)


class HoldResponse(BaseModel):
    """Public view of a hold. user_id and inventory counters are never exposed."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ticket_type_id: uuid.UUID
    qty: int
    status: str
    expires_at: datetime
    created_at: datetime
