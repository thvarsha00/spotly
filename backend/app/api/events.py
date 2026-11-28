"""
Public Events API — Phase 5.

Endpoints
---------
GET /events               Paginated list of published events (no auth required).
GET /events/{event_id}    Single published event by UUID (no auth required).

Design rules
------------
- Only published events are ever returned.
- Draft events and nonexistent events produce identical 404 responses.
- Ticket tier availability is computed in the schema layer; held/sold are
  never transmitted to callers.
- selectinload avoids N+1 queries: one SELECT for events, one IN-query for
  all their ticket_types.
- The database is never modified.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.db import get_db
from app.models.event import Event
from app.schemas.events import EventListResponse, EventResponse

router = APIRouter(prefix="/events", tags=["events"])


@router.get(
    "",
    response_model=EventListResponse,
    summary="List published events",
    description=(
        "Return a paginated list of published events sorted by start time (ascending). "
        "No authentication required."
    ),
)
def list_events(
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[
        int,
        Query(ge=1, le=100, description="Maximum number of events to return (1–100)."),
    ] = 20,
    offset: Annotated[
        int,
        Query(ge=0, description="Number of events to skip before returning results."),
    ] = 0,
) -> EventListResponse:
    published_filter = Event.status == "published"

    # Single COUNT query — no subquery needed for a simple filter.
    total: int = db.scalar(
        select(func.count(Event.id)).where(published_filter)
    ) or 0

    # Fetch the requested page; selectinload issues one IN-query for all
    # ticket_types rather than a per-row lazy load.
    events = db.scalars(
        select(Event)
        .where(published_filter)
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
        "Returns 404 for both nonexistent events and draft events — "
        "the two cases are indistinguishable to callers. "
        "No authentication required."
    ),
)
def get_event(
    event_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
) -> EventResponse:
    # FastAPI validates event_id as a UUID before this function is called.
    # Non-UUID strings therefore produce 422 automatically.
    event = db.scalar(
        select(Event)
        .where(Event.id == event_id, Event.status == "published")
        .options(selectinload(Event.ticket_types))
    )
    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Event not found",
        )
    return EventResponse.model_validate(event)
