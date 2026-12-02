import uuid
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_admin
from app.db import get_db
from app.models.audit import AuditLog
from app.models.event import Event
from app.models.user import User
from app.schemas.auth import UserResponse
from app.schemas.events import (
    AdminEventListResponse,
    AdminEventResponse,
    EventReviewRequest,
)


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
    """Promote a customer account to organizer and record the action."""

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

    db.add(
        AuditLog(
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
    )

    try:
        db.commit()
        db.refresh(target_user)
    except Exception:
        db.rollback()
        raise

    return target_user


@router.get(
    "/events",
    response_model=AdminEventListResponse,
    summary="List events for moderation",
)
def list_events_for_moderation(
    admin_user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    event_status: Annotated[
        Literal[
            "draft",
            "pending_review",
            "published",
            "rejected",
            "all",
        ],
        Query(alias="status"),
    ] = "pending_review",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AdminEventListResponse:
    """Return a paginated moderation queue."""

    filters = []

    if event_status != "all":
        filters.append(Event.status == event_status)

    total = db.scalar(
        select(func.count(Event.id)).where(*filters)
    ) or 0

    rows = db.execute(
        select(Event, User.email)
        .outerjoin(User, Event.organizer_id == User.id)
        .where(*filters)
        .order_by(
            Event.submitted_at.desc().nullslast(),
            Event.created_at.desc(),
        )
        .offset(offset)
        .limit(limit)
        .options(selectinload(Event.ticket_types))
    ).all()

    items = []

    for event, organizer_email in rows:
        response = AdminEventResponse.model_validate(event)
        response = response.model_copy(
            update={"organizer_email": organizer_email}
        )
        items.append(response)

    return AdminEventListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=items,
    )


@router.patch(
    "/events/{event_id}/review",
    response_model=AdminEventResponse,
    summary="Approve or reject an event",
)
def review_event(
    event_id: uuid.UUID,
    request: EventReviewRequest,
    admin_user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> AdminEventResponse:
    """Review a pending event using a row lock."""

    event = db.scalar(
        select(Event)
        .where(Event.id == event_id)
        .options(selectinload(Event.ticket_types))
        .with_for_update()
    )

    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Event not found.",
        )

    if event.status != "pending_review":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only events pending review can be approved or rejected.",
        )

    previous_status = event.status
    new_status = (
        "published"
        if request.decision == "approved"
        else "rejected"
    )

    now = datetime.now(timezone.utc)

    event.status = new_status
    event.reviewed_by = admin_user.id
    event.reviewed_at = now
    event.review_note = request.review_note

    db.add(
        AuditLog(
            actor_id=admin_user.id,
            action=f"event.{request.decision}",
            entity="event",
            entity_id=str(event.id),
            detail={
                "previous_status": previous_status,
                "new_status": new_status,
                "review_note": request.review_note,
            },
        )
    )

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    organizer_email = db.scalar(
        select(User.email).where(User.id == event.organizer_id)
    )

    response = AdminEventResponse.model_validate(event)

    return response.model_copy(
        update={"organizer_email": organizer_email}
    )
