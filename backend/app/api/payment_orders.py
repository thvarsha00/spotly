"""Razorpay order creation for active Spotly ticket holds.

Creating a provider order never confirms a booking or changes inventory.
An unresolved creating_order record must be reconciled before another
provider order can be attempted.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.config import settings
from app.db import get_db
from app.models import AuditLog, Event, Hold, TicketType, User
from app.models.payment import Payment
from app.services.razorpay_client import RazorpayAPIError, RazorpayClient


router = APIRouter(prefix="/payments", tags=["payments"])


class PaymentOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hold_id: uuid.UUID


def _payment_order_response(payment: Payment) -> dict:
    return {
        "payment_id": str(payment.id),
        "order_id": payment.provider_order_id,
        "key_id": settings.RAZORPAY_KEY_ID,
        "amount": payment.amount_paise,
        "currency": payment.currency,
        "receipt": payment.receipt,
        "status": payment.status,
    }


@router.post("/orders", status_code=status.HTTP_201_CREATED)
def create_payment_order(
    body: PaymentOrderRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not settings.PAYMENTS_ENABLED:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Online payments are currently unavailable",
        )

    role = str(getattr(current_user.role, "value", current_user.role))
    if role != "customer":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only customers can create payment orders",
        )

    try:
        # Lock the hold first. This serializes concurrent order requests
        # for the same hold and preserves Spotly's hold-first lock order.
        hold = db.execute(
            select(Hold)
            .where(Hold.id == body.hold_id)
            .with_for_update()
        ).scalar_one_or_none()

        if hold is None or hold.user_id != current_user.id:
            db.rollback()
            raise HTTPException(
                status.HTTP_404_NOT_FOUND,
                "Hold not found",
            )

        if hold.status != "active":
            db.rollback()
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "This hold is no longer active",
            )


        # Lock the ticket row after the hold. Read the price from PostgreSQL.
        ticket = db.execute(
            select(TicketType)
            .join(Event, Event.id == TicketType.event_id)
            .where(
                TicketType.id == hold.ticket_type_id,
                Event.status == "published",
            )
            .with_for_update(of=TicketType)
        ).scalar_one_or_none()

        if ticket is None:
            db.rollback()
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "The event is no longer available for booking",
            )
        # Check expiry only after acquiring both locks. This prevents
        # a request waiting on the ticket row from using an expired hold.
        database_now = db.scalar(select(func.clock_timestamp()))
        if hold.expires_at <= database_now:
            db.rollback()
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "This hold has expired",
            )

        if ticket.price_paise <= 0:
            db.rollback()
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Free tickets do not require online payment",
            )

        amount_paise = int(ticket.price_paise) * int(hold.qty)

        # The unique hold_id constraint guarantees one local payment record
        # per hold. The hold lock serializes requests before this lookup.
        existing = db.execute(
            select(Payment).where(Payment.hold_id == hold.id)
        ).scalar_one_or_none()

        if existing is not None:
            if existing.status == "created" and existing.provider_order_id:
                result = _payment_order_response(existing)
                db.commit()
                return result

            db.rollback()
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "A payment order for this hold is already being processed. "
                "It must be reconciled before another attempt.",
            )

        payment = Payment(
            id=uuid.uuid4(),
            hold_id=hold.id,
            user_id=current_user.id,
            receipt=f"spotly_{uuid.uuid4().hex}",
            amount_paise=amount_paise,
            currency="INR",
            status="creating_order",
        )

        db.add(payment)
        db.flush()

        db.add(
            AuditLog(
                actor_id=current_user.id,
                action="payment.order_creation_started",
                entity="payment",
                entity_id=str(payment.id),
                detail={
                    "hold_id": str(hold.id),
                    "amount_paise": amount_paise,
                    "currency": "INR",
                },
            )
        )

        # Commit the local record BEFORE contacting Razorpay.
        # If the external call becomes uncertain, this record blocks retries.
        db.commit()
        db.refresh(payment)

    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise

    # Never hold a PostgreSQL transaction open during the provider request.
    try:
        client = RazorpayClient(
            settings.RAZORPAY_KEY_ID,
            settings.RAZORPAY_KEY_SECRET,
        )

        provider_order = client.create_order(
            amount_paise=payment.amount_paise,
            currency=payment.currency,
            receipt=payment.receipt,
            notes={
                "hold_id": str(payment.hold_id),
                "spotly_payment_id": str(payment.id),
            },
        )

        if provider_order.get("status") != "created":
            raise RazorpayAPIError(
                "Razorpay did not return a newly created order."
            )

    except (RazorpayAPIError, ValueError):
        # Leave status as creating_order. Do not retry automatically.
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Payment order creation could not be confirmed. "
            "Please contact support before retrying.",
        )

    try:
        payment_record = db.execute(
            select(Payment)
            .where(Payment.id == payment.id)
            .with_for_update()
        ).scalar_one()

        payment_record.provider_order_id = provider_order["id"]
        payment_record.status = "created"

        db.add(
            AuditLog(
                actor_id=current_user.id,
                action="payment.order_created",
                entity="payment",
                entity_id=str(payment.id),
                detail={
                    "hold_id": str(payment.hold_id),
                    "provider_order_id": provider_order["id"],
                    "amount_paise": payment.amount_paise,
                },
            )
        )

        db.commit()
        db.refresh(payment_record)

        return _payment_order_response(payment_record)

    except Exception:
        db.rollback()
        # The provider may already have created the order.
        # Keep the local record unresolved; never create another blindly.
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "The payment order needs reconciliation before it can be used.",
        )
