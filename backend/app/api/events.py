"""
Events API — Phase 5 and Phase 7.

Endpoints
---------
GET /events               Paginated list of published events.
GET /events/{event_id}    Single published event by UUID.
POST /events              Create a draft event (organizer/admin only).

Design rules
------------
- Public GET endpoints return only published events.
- Draft and nonexistent events produce identical 404 responses.
- Ticket availability is computed in the schema layer.
- Internal inventory counters are never exposed publicly.
- selectinload avoids N+1 queries.
- Event and initial ticket tier creation are atomic.
- The organizer is taken from the authenticated user.
- Newly created events always start as drafts.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_organizer
from app.db import get_db
from app.models.event import Event
from app.models.ticket_type import TicketType
from app.models.user import User
from app.schemas.events import (
    EventCreateRequest,
    EventListResponse,
    EventResponse,
)

router = APIRouter(prefix="/events", tags=["events"])


@router.post(
    "",
    response_model=EventResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a draft event",
    description=(
        "Create a new draft event and its initial ticket tier. "
        "Only organizers and admins can create events."
    ),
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
    "",
    response_model=EventListResponse,
    summary="List published events",
    description=(
        "Return a paginated list of published events sorted by start time "
        "(ascending). No authentication required."
    ),
)
def list_events(
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[
        int,
        Query(
            ge=1,
            le=100,
            description="Maximum number of events to return (1–100).",
        ),
    ] = 20,
    offset: Annotated[
        int,
        Query(
            ge=0,
            description="Number of events to skip before returning results.",
        ),
    ] = 0,
    category: Annotated[
        str | None,
        Query(description="Optional genre/category filter."),
    ] = None,
) -> EventListResponse:
    filters = [Event.status == "published"]
    if category is not None and category.strip():
        filters.append(Event.category == category.strip())

    total: int = db.scalar(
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
        items=[EventResponse.model_validate(event) for event in events],
    )


@router.get(
    "/{event_id}",
    response_model=EventResponse,
    summary="Get a single published event",
    description=(
        "Return one published event with ticket tier availability. "
        "Returns 404 for both nonexistent events and draft events. "
        "No authentication required."
    ),
)
def get_event(
    event_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
) -> EventResponse:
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
