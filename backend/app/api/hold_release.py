"""DELETE /holds/{hold_id} (Phase 8B). Kept in its own router so holds.py is untouched."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db import get_db
from app.hold_lifecycle import release_hold
from app.models import User
from app.schemas.hold_lifecycle import HoldStateResponse

router = APIRouter(prefix="/holds", tags=["holds"])


@router.delete("/{hold_id}", response_model=HoldStateResponse)
def delete_hold(
    hold_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = current_user.role
    if str(getattr(role, "value", role)) != "customer":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only customers can release holds")

    result = release_hold(db, hold_id, current_user.id)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Hold not found")
    hold, outcome = result

    if outcome in ("released", "already_released"):  # DELETE is idempotent
        return hold
    if outcome == "confirmed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Confirmed holds cannot be released")
    raise HTTPException(status.HTTP_409_CONFLICT, "Hold has expired")
