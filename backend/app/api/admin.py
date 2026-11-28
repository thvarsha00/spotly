
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db import get_db
from app.models.audit import AuditLog
from app.models.user import User
from app.schemas.auth import UserResponse


router = APIRouter(prefix="/admin", tags=["admin"])


@router.post(
    "/organizers/{user_id}",
    response_model=UserResponse,
    summary="Promote a customer to organizer",
)
def promote_to_organizer(
    user_id: uuid.UUID,
    admin_user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    """
    Promote an existing customer account to organizer.

    Only admins can perform this operation.
    The target user is locked during promotion to prevent concurrent
    role changes from racing.
    Every successful promotion is recorded in the audit log.
    """

    target_user = db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
    )

    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    if target_user.role != "customer":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot promote a user with role '{target_user.role}'.",
        )

    previous_role = target_user.role
    target_user.role = "organizer"

    audit_log = AuditLog(
        actor_id=admin_user.id,
        action="user.promoted_to_organizer",
        entity="user",
        entity_id=str(target_user.id),
        detail={
            "email": target_user.email,
            "previous_role": previous_role,
            "new_role": "organizer",
        },
    )

    db.add(audit_log)

    db.commit()
    db.refresh(target_user)

    return target_user
