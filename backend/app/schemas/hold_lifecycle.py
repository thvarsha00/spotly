"""Response schema for DELETE /holds/{hold_id}."""
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class HoldStateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ticket_type_id: uuid.UUID
    qty: int
    status: str
    closed_at: datetime | None
