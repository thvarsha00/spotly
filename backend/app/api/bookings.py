"""Booking confirmation endpoint with transactional inventory and idempotency."""

import hashlib
import json
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.config import settings
from app.db import get_db
from app.models import (
    AuditLog,
    Booking,
    Hold,
    IdempotencyKey,
    TicketType,
    User,
)
from app.schemas.bookings import BookingConfirmRequest, BookingResponse


router = APIRouter(prefix="/bookings", tags=["bookings"])


def _role_name(user: User) -> str:
    """Normalize role values whether stored as strings or enums."""
    role = user.role
    return str(getattr(role, "value", role)).lower()


def _request_hash(hold_id: uuid.UUID) -> str:
    """Create a stable hash for the confirmation request."""
    canonical_request = json.dumps(
        {"hold_id": str(hold_id)},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()


@router.post(
    "/confirm",
    response_model=BookingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Confirm a ticket hold",
    description=(
        "Converts an active ticket hold into a confirmed demo booking. "
        "This endpoint does not process payments."
    ),
)
def confirm_booking(
    payload: BookingConfirmRequest,
    idempotency_key: str = Header(
        ...,
        alias="Idempotency-Key",
        min_length=1,
        max_length=255,
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if _role_name(current_user) != "customer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only customers can confirm bookings",
        )

    if not idempotency_key.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Idempotency-Key cannot be blank",
        )

    request_hash = _request_hash(payload.hold_id)

    try:
        # Insert the idempotency record first. PostgreSQL's unique constraint
        # serializes concurrent requests using the same user/key combination.
        inserted_id = db.execute(
            pg_insert(IdempotencyKey)
            .values(
                id=uuid.uuid4(),
                user_id=current_user.id,
                key=idempotency_key,
                request_hash=request_hash,
            )
            .on_conflict_do_nothing(
                index_elements=[
                    IdempotencyKey.user_id,
                    IdempotencyKey.key,
                ]
            )
            .returning(IdempotencyKey.id)
        ).scalar_one_or_none()

        idempotency_record = db.execute(
            select(IdempotencyKey)
            .where(
                IdempotencyKey.user_id == current_user.id,
                IdempotencyKey.key == idempotency_key,
            )
            .with_for_update(of=IdempotencyKey)
        ).scalar_one_or_none()

        if idempotency_record is None:
            raise RuntimeError("Idempotency record was not created or found")

        # A previously completed request must return its original response.
        if inserted_id is None:
            if idempotency_record.request_hash != request_hash:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Idempotency key was already used for a different request",
                )

            if (
                idempotency_record.response_status is None
                or idempotency_record.response_body is None
            ):
                raise RuntimeError(
                    "Existing idempotency record has no stored response"
                )

            replay_status = idempotency_record.response_status
            replay_body = idempotency_record.response_body

            db.rollback()

            return JSONResponse(
                status_code=replay_status,
                content=replay_body,
            )

        # Lock the customer's hold before touching ticket inventory.
        hold = db.execute(
            select(Hold)
            .where(
                Hold.id == payload.hold_id,
                Hold.user_id == current_user.id,
            )
            .with_for_update(of=Hold)
        ).scalar_one_or_none()

        if hold is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Hold not found",
            )

        # Attach the foreign key only after the hold has been verified
        # as belonging to the authenticated customer.
        idempotency_record.hold_id = hold.id

        if hold.status != "active":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Hold cannot be confirmed because its status is '{hold.status}'",
            )

        # Lock the ticket type second, following the existing lifecycle lock order.
        ticket_type = db.execute(
            select(TicketType)
            .where(TicketType.id == hold.ticket_type_id)
            .with_for_update(of=TicketType)
        ).scalar_one_or_none()

        if ticket_type is None:
            raise RuntimeError("Ticket type referenced by hold does not exist")

        # Check the database clock only after acquiring both locks.
        db_now = db.execute(
            select(func.clock_timestamp())
        ).scalar_one()

        # An expired hold must release its inventory, even when confirmation
        # is the operation that discovers the expiry.
        if hold.expires_at <= db_now:
            released_id = db.execute(
                update(TicketType)
                .where(
                    TicketType.id == hold.ticket_type_id,
                    TicketType.held >= hold.qty,
                )
                .values(
                    held=TicketType.held - hold.qty,
                )
                .returning(TicketType.id)
            ).scalar_one_or_none()

            if released_id is None:
                raise RuntimeError(
                    "Inventory invariant failed while expiring a hold"
                )

            hold.status = "expired"
            hold.closed_at = db_now

            db.add(
                AuditLog(
                    actor_id=None,
                    action="hold.expired",
                    entity="hold",
                    entity_id=str(hold.id),
                    detail={
                        "ticket_type_id": str(hold.ticket_type_id),
                        "qty": hold.qty,
                        "reason": "expired_during_booking_confirmation",
                    },
                )
            )

            expired_body = {"detail": "Hold has expired"}

            idempotency_record.response_status = status.HTTP_409_CONFLICT
            idempotency_record.response_body = expired_body

            db.commit()

            return JSONResponse(
                status_code=status.HTTP_409_CONFLICT,
                content=expired_body,
            )

        # Paid tickets must use the verified payment flow when payments
        # are enabled. Free tickets can still use direct confirmation.
        if settings.PAYMENTS_ENABLED and ticket_type.price_paise > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Paid tickets must be confirmed through payment verification",
            )

        # Convert held inventory into sold inventory atomically.
        updated_ticket_id = db.execute(
            update(TicketType)
            .where(
                TicketType.id == hold.ticket_type_id,
                TicketType.held >= hold.qty,
                TicketType.sold + hold.qty <= TicketType.capacity,
            )
            .values(
                held=TicketType.held - hold.qty,
                sold=TicketType.sold + hold.qty,
            )
            .returning(TicketType.id)
        ).scalar_one_or_none()

        if updated_ticket_id is None:
            raise RuntimeError(
                "Inventory invariant failed during booking confirmation"
            )

        hold.status = "confirmed"
        hold.closed_at = db_now

        booking = Booking(
            hold_id=hold.id,
            user_id=current_user.id,
            ticket_type_id=hold.ticket_type_id,
            qty=hold.qty,
            status="confirmed",
        )

        db.add(booking)
        db.flush()
        db.refresh(booking)

        db.add(
            AuditLog(
                actor_id=current_user.id,
                action="booking.confirmed",
                entity="booking",
                entity_id=str(booking.id),
                detail={
                    "hold_id": str(hold.id),
                    "ticket_type_id": str(hold.ticket_type_id),
                    "qty": hold.qty,
                    "payment_processed": False,
                },
            )
        )

        response_body = jsonable_encoder(
            BookingResponse.model_validate(booking)
        )

        # Store the exact response in the same transaction as the booking.
        idempotency_record.response_status = status.HTTP_201_CREATED
        idempotency_record.response_body = response_body

        db.commit()

        return JSONResponse(
            status_code=status.HTTP_201_CREATED,
            content=response_body,
        )

    except Exception:
        db.rollback()
        raise
