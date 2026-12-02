"""
Events API — public events, organizer management, and submissions.

Public endpoints expose published events only.
Organizers can manage their own events and submit them for review.
"""

import uuid
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_organizer
from app.db import get_db
from app.models.audit import AuditLog
from app.models.event import Event
from app.models.ticket_type import TicketType
from app.models.user import User
from app.schemas.events import (
    EventCreateRequest,
    EventListResponse,
    EventResponse,
    OrganizerEventListResponse,
    OrganizerEventResponse,
)

router = APIRouter(prefix="/events", tags=["events"])


@router.post(
    "",
    response_model=EventResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a draft event",
)
def create_event(
    request: EventCreateRequest,
    current_user: Annotated[User, Depends(require_organizer)],
    db: Annotated[Session, Depends(get_db)],
) -> EventResponse:
    """Create an event and its initial ticket tier atomically."""

    event = Event(
        organizer_id=current_user.id,
        title=request.title,
        city=request.city,
        venue=request.venue,
        starts_at=request.starts_at,
        description=request.description,
        status="draft",
    )

    try:
        db.add(event)
        db.flush()

        ticket_tier = TicketType(
            event_id=event.id,
            name=request.ticket_tier.name,
            price_paise=request.ticket_tier.price_paise,
            capacity=request.ticket_tier.capacity,
            held=0,
            sold=0,
        )

        db.add(ticket_tier)
        db.commit()

    except Exception:
        db.rollback()
        raise

    created_event = db.scalar(
        select(Event)
        .where(Event.id == event.id)
        .options(selectinload(Event.ticket_types))
    )

    if created_event is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Event creation failed.",
        )

    return EventResponse.model_validate(created_event)


@router.get(
    "/mine",
    response_model=OrganizerEventListResponse,
    summary="List the current organizer's events",
)
def list_my_events(
    current_user: Annotated[User, Depends(require_organizer)],
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    event_status: Annotated[
        Literal["draft", "pending_review", "published", "rejected"] | None,
        Query(alias="status"),
    ] = None,
) -> OrganizerEventListResponse:
    """Return only events owned by the authenticated user."""

    filters = [Event.organizer_id == current_user.id]

    if event_status is not None:
        filters.append(Event.status == event_status)

    total = db.scalar(
        select(func.count(Event.id)).where(*filters)
    ) or 0

    events = db.scalars(
        select(Event)
        .where(*filters)
        .order_by(Event.created_at.desc(), Event.id.asc())
        .offset(offset)
        .limit(limit)
        .options(selectinload(Event.ticket_types))
    ).all()

    return OrganizerEventListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[
            OrganizerEventResponse.model_validate(event)
            for event in events
        ],
    )


@router.post(
    "/{event_id}/submit",
    response_model=OrganizerEventResponse,
    summary="Submit an event for admin review",
)
def submit_event(
    event_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_organizer)],
    db: Annotated[Session, Depends(get_db)],
) -> OrganizerEventResponse:
    """
    Submit an owned draft or rejected event for moderation.

    The event is locked while its status is changed.
    """

    event = db.scalar(
        select(Event)
        .where(Event.id == event_id)
        .with_for_update()
    )

    if event is None or event.organizer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Event not found",
        )

    if event.status not in ("draft", "rejected"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft or rejected events can be submitted.",
        )

    previous_status = event.status
    now = datetime.now(timezone.utc)

    event.status = "pending_review"
    event.submitted_at = now
    event.reviewed_by = None
    event.reviewed_at = None
    event.review_note = None

    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="event.submitted",
            entity="event",
            entity_id=str(event.id),
            detail={
                "previous_status": previous_status,
                "new_status": "pending_review",
            },
        )
    )

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    submitted_event = db.scalar(
        select(Event)
        .where(Event.id == event_id)
        .options(selectinload(Event.ticket_types))
    )

    if submitted_event is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not retrieve the submitted event.",
        )

    return OrganizerEventResponse.model_validate(submitted_event)


@router.get(
    "",
    response_model=EventListResponse,
    summary="List published events",
)
def list_events(
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[
        int,
        Query(ge=1, le=100),
    ] = 20,
    offset: Annotated[
        int,
        Query(ge=0),
    ] = 0,
    category: Annotated[
        str | None,
        Query(description="Optional genre/category filter."),
    ] = None,
) -> EventListResponse:
    """Return published events only."""

    filters = [Event.status == "published"]

    if category is not None and category.strip():
        filters.append(Event.category == category.strip())

    total = db.scalar(
        select(func.count(Event.id)).where(*filters)
    ) or 0

    events = db.scalars(
        select(Event)
        .where(*filters)
        .order_by(Event.starts_at.asc(), Event.id.asc())
        .offset(offset)
        .limit(limit)
        .options(selectinload(Event.ticket_types))
    ).all()

    return EventListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[
            EventResponse.model_validate(event)
            for event in events
        ],
    )


@router.get(
    "/{event_id}",
    response_model=EventResponse,
    summary="Get a single published event",
)
def get_event(
    event_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
) -> EventResponse:
    """Return a published event or the same 404 for hidden events."""

    event = db.scalar(
        select(Event)
        .where(
            Event.id == event_id,
            Event.status == "published",
        )
        .options(selectinload(Event.ticket_types))
    )

    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Event not found",
        )

    return EventResponse.model_validate(event)


