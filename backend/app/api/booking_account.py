"""Customer booking history and safe booking cancellation endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db import get_db
from app.models import AuditLog, Booking, Event, Hold, Payment, TicketType, User
from app.schemas.booking_history import (
    BookingCancellationResponse,
    BookingHistoryItem,
    HoldHistoryItem,
    MyBookingsResponse,
)

router = APIRouter(tags=["bookings"])


def _role_name(user: User) -> str:
    role = user.role
    return str(getattr(role, "value", role)).lower()


@router.get(
    "/bookings/me",
    response_model=MyBookingsResponse,
    summary="Get the current customer's holds and bookings",
)
def get_my_bookings(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if _role_name(current_user) != "customer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only customers can view booking history",
        )

    hold_rows = db.execute(
        select(Hold, TicketType, Event)
        .join(TicketType, TicketType.id == Hold.ticket_type_id)
        .join(Event, Event.id == TicketType.event_id)
        .where(Hold.user_id == current_user.id)
        .order_by(Hold.created_at.desc(), Hold.id.desc())
    ).all()

    booking_rows = db.execute(
        select(Booking, TicketType, Event)
        .join(TicketType, TicketType.id == Booking.ticket_type_id)
        .join(Event, Event.id == TicketType.event_id)
        .where(Booking.user_id == current_user.id)
        .order_by(Booking.created_at.desc(), Booking.id.desc())
    ).all()

    holds = [
        HoldHistoryItem(
            id=hold.id,
            ticket_type_id=ticket.id,
            ticket_type_name=ticket.name,
            event_id=event.id,
            event_title=event.title,
            qty=hold.qty,
            status=hold.status,
            expires_at=hold.expires_at,
            created_at=hold.created_at,
            closed_at=hold.closed_at,
        )
        for hold, ticket, event in hold_rows
    ]

    bookings = [
        BookingHistoryItem(
            id=booking.id,
            hold_id=booking.hold_id,
            ticket_type_id=ticket.id,
            ticket_type_name=ticket.name,
            event_id=event.id,
            event_title=event.title,
            ticket_price_paise=ticket.price_paise,
            event_city=event.city,
            event_venue=event.venue,
            event_starts_at=event.starts_at,
            qty=booking.qty,
            status=booking.status,
            created_at=booking.created_at,
            cancelled_at=booking.cancelled_at,
        )
        for booking, ticket, event in booking_rows
    ]

    return MyBookingsResponse(holds=holds, bookings=bookings)


@router.delete(
    "/bookings/{booking_id}",
    response_model=BookingCancellationResponse,
    summary="Cancel the current customer's confirmed booking",
    description=(
        "Cancels only the authenticated customer's booking and restores its "
        "ticket inventory once. This demo endpoint does not process refunds."
    ),
)
def cancel_booking(
    booking_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if _role_name(current_user) != "customer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only customers can cancel bookings",
        )

    try:
        # Discover the hold ID without locking. Lock the hold first below.
        hold_id = db.execute(
            select(Booking.hold_id).where(
                Booking.id == booking_id,
                Booking.user_id == current_user.id,
            )
        ).scalar_one_or_none()

        if hold_id is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Booking not found",
            )

        # Preserve the lifecycle lock order: hold, booking, ticket type.
        hold = db.execute(
            select(Hold)
            .where(
                Hold.id == hold_id,
                Hold.user_id == current_user.id,
            )
            .with_for_update(of=Hold)
        ).scalar_one_or_none()

        if hold is None:
            raise RuntimeError("Booking references a missing customer hold")

        booking = db.execute(
            select(Booking)
            .where(
                Booking.id == booking_id,
                Booking.user_id == current_user.id,
            )
            .with_for_update(of=Booking)
        ).scalar_one_or_none()

        if booking is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Booking not found",
            )

        # Repeated cancellation must not restore inventory again.
        if booking.status == "cancelled":
            result = BookingCancellationResponse.model_validate(booking)
            db.rollback()
            return result

        if booking.status != "confirmed":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Booking cannot be cancelled from status '{booking.status}'",
            )

        payment = db.execute(
            select(Payment).where(Payment.hold_id == booking.hold_id)
        ).scalar_one_or_none()

        if payment is not None and payment.status in {"captured", "refund_pending"}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Paid booking cancellation is unavailable until "
                    "refund processing is implemented."
                ),
            )

        ticket = db.execute(
            select(TicketType)
            .where(TicketType.id == booking.ticket_type_id)
            .with_for_update(of=TicketType)
        ).scalar_one_or_none()

        if ticket is None:
            raise RuntimeError("Booking references a missing ticket type")

        db_now = db.execute(
            select(func.clock_timestamp())
        ).scalar_one()

        # Conditional update prevents a negative sold counter.
        restored_id = db.execute(
            update(TicketType)
            .where(
                TicketType.id == booking.ticket_type_id,
                TicketType.sold >= booking.qty,
            )
            .values(sold=TicketType.sold - booking.qty)
            .returning(TicketType.id)
            .execution_options(synchronize_session=False)
        ).scalar_one_or_none()

        if restored_id is None:
            raise RuntimeError(
                "Inventory invariant failed while cancelling booking"
            )

        booking.status = "cancelled"
        booking.cancelled_at = db_now

        db.add(
            AuditLog(
                actor_id=current_user.id,
                action="booking.cancelled",
                entity="booking",
                entity_id=str(booking.id),
                detail={
                    "hold_id": str(booking.hold_id),
                    "ticket_type_id": str(booking.ticket_type_id),
                    "qty": booking.qty,
                    "inventory_restored": True,
                    "refund_processed": False,
                },
            )
        )

        db.commit()
        db.refresh(booking)

        return BookingCancellationResponse.model_validate(booking)

    except Exception:
        db.rollback()
        raise
