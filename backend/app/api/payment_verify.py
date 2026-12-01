"""Server-side Razorpay payment verification and booking confirmation."""

import hashlib
import json
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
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
from app.models.payment import Payment
from app.schemas.bookings import BookingResponse
from app.services.payment_verification import (
    PaymentVerificationError,
    validate_captured_payment,
    verify_razorpay_signature,
)
from app.services.razorpay_client import (
    RazorpayAPIError,
    RazorpayClient,
)


router = APIRouter(prefix="/payments", tags=["payments"])


class PaymentVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hold_id: uuid.UUID
    razorpay_order_id: str = Field(min_length=1, max_length=100)
    razorpay_payment_id: str = Field(min_length=1, max_length=100)
    razorpay_signature: str = Field(min_length=1, max_length=128)


def _role_name(user: User) -> str:
    role = user.role
    return str(getattr(role, "value", role)).lower()


def _request_hash(payload: PaymentVerifyRequest) -> str:
    canonical = json.dumps(
        {
            "hold_id": str(payload.hold_id),
            "order_id": payload.razorpay_order_id,
            "payment_id": payload.razorpay_payment_id,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _booking_body(booking: Booking) -> dict:
    return jsonable_encoder(BookingResponse.model_validate(booking))


def _store_response(record, response_status: int, response_body: dict) -> None:
    record.response_status = response_status
    record.response_body = response_body


@router.post(
    "/verify",
    summary="Verify a Razorpay payment and confirm its booking",
)
def verify_payment(
    payload: PaymentVerifyRequest,
    idempotency_key: str = Header(
        ...,
        alias="Idempotency-Key",
        min_length=1,
        max_length=255,
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not settings.PAYMENTS_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Online payments are currently unavailable",
        )

    if _role_name(current_user) != "customer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only customers can verify payments",
        )

    if not idempotency_key.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Idempotency-Key cannot be blank",
        )

    # Read the local payment before contacting the provider.
    # No database locks are held during the network request.
    local_payment = db.execute(
        select(Payment)
        .join(Hold, Hold.id == Payment.hold_id)
        .where(
            Payment.hold_id == payload.hold_id,
            Payment.user_id == current_user.id,
            Hold.user_id == current_user.id,
        )
    ).scalar_one_or_none()

    if local_payment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payment record not found",
        )

    if local_payment.provider_order_id != payload.razorpay_order_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Razorpay order does not match this payment",
        )

    if not verify_razorpay_signature(
        payload.razorpay_order_id,
        payload.razorpay_payment_id,
        payload.razorpay_signature,
        settings.RAZORPAY_KEY_SECRET or "",
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Razorpay payment signature",
        )

    # Fetch authoritative payment details from Razorpay.
    try:
        provider_payment = RazorpayClient(
            settings.RAZORPAY_KEY_ID or "",
            settings.RAZORPAY_KEY_SECRET or "",
        ).fetch_payment(payload.razorpay_payment_id)

        validate_captured_payment(
            provider_payment,
            expected_order_id=payload.razorpay_order_id,
            expected_payment_id=payload.razorpay_payment_id,
            expected_amount_paise=local_payment.amount_paise,
            expected_currency=local_payment.currency,
        )

    except PaymentVerificationError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except (RazorpayAPIError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Payment status could not be verified with Razorpay",
        )

    request_hash = _request_hash(payload)

    try:
        # Idempotency record is locked before lifecycle rows.
        db.execute(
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
        )

        record = db.execute(
            select(IdempotencyKey)
            .where(
                IdempotencyKey.user_id == current_user.id,
                IdempotencyKey.key == idempotency_key,
            )
            .with_for_update(of=IdempotencyKey)
        ).scalar_one_or_none()

        if record is None:
            raise RuntimeError("Payment idempotency record was not found")

        if record.request_hash != request_hash:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency key was already used for a different request",
            )

        if (
            record.response_status is not None
            and record.response_body is not None
        ):
            replay_status = record.response_status
            replay_body = record.response_body
            db.rollback()
            return JSONResponse(
                status_code=replay_status,
                content=replay_body,
            )

        # Lifecycle lock order: hold, ticket type, payment.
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

        record.hold_id = hold.id

        ticket = db.execute(
            select(TicketType)
            .where(TicketType.id == hold.ticket_type_id)
            .with_for_update(of=TicketType)
        ).scalar_one_or_none()

        if ticket is None:
            raise RuntimeError("Ticket type referenced by hold does not exist")

        payment = db.execute(
            select(Payment)
            .where(
                Payment.id == local_payment.id,
                Payment.hold_id == hold.id,
                Payment.user_id == current_user.id,
            )
            .with_for_update(of=Payment)
        ).scalar_one_or_none()

        if payment is None:
            raise RuntimeError("Payment record disappeared during verification")

        if payment.provider_order_id != payload.razorpay_order_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Payment order changed during verification",
            )

        # A repeated capture with the same payment ID may safely return
        # the existing booking, even with a different idempotency key.
        if payment.status == "captured":
            if payment.provider_payment_id != payload.razorpay_payment_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "A different payment is already recorded for this hold. "
                        "Manual payment reconciliation is required."
                    ),
                )

            existing_booking = db.execute(
                select(Booking).where(Booking.hold_id == hold.id)
            ).scalar_one_or_none()

            if existing_booking is not None:
                body = _booking_body(existing_booking)
                _store_response(record, status.HTTP_201_CREATED, body)
                db.commit()
                return JSONResponse(
                    status_code=status.HTTP_201_CREATED,
                    content=body,
                )

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Captured payment has no associated booking; manual review required",
            )

        if payment.status != "created":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Payment cannot be confirmed from status '{payment.status}'",
            )

        db_now = db.execute(
            select(func.clock_timestamp())
        ).scalar_one()

        # The provider has captured the money, but the reservation may
        # have expired while the customer was completing checkout.
        if hold.status != "active" or hold.expires_at <= db_now:
            if hold.status == "active":
                released_id = db.execute(
                    update(TicketType)
                    .where(
                        TicketType.id == ticket.id,
                        TicketType.held >= hold.qty,
                    )
                    .values(held=TicketType.held - hold.qty)
                    .returning(TicketType.id)
                ).scalar_one_or_none()

                if released_id is None:
                    raise RuntimeError(
                        "Inventory invariant failed while expiring paid hold"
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
                            "ticket_type_id": str(ticket.id),
                            "qty": hold.qty,
                            "reason": "expired_during_payment_verification",
                        },
                    )
                )

            payment.status = "refund_pending"
            payment.provider_payment_id = payload.razorpay_payment_id
            payment.captured_at = db_now

            db.add(
                AuditLog(
                    actor_id=current_user.id,
                    action="payment.refund_review_required",
                    entity="payment",
                    entity_id=str(payment.id),
                    detail={
                        "hold_id": str(hold.id),
                        "provider_payment_id": payload.razorpay_payment_id,
                        "amount_paise": payment.amount_paise,
                        "reason": "payment_captured_after_hold_expiry_or_release",
                    },
                )
            )

            body = {
                "detail": (
                    "Payment was captured, but the hold expired or was released. "
                    "Manual refund review is required."
                )
            }
            _store_response(record, status.HTTP_409_CONFLICT, body)
            db.commit()

            return JSONResponse(
                status_code=status.HTTP_409_CONFLICT,
                content=body,
            )

        if ticket.price_paise <= 0:
            raise RuntimeError("A payment record exists for a free ticket")

        expected_amount = int(ticket.price_paise) * int(hold.qty)
        if payment.amount_paise != expected_amount:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Stored payment amount no longer matches ticket inventory",
            )

        # Atomic held -> sold conversion.
        updated_id = db.execute(
            update(TicketType)
            .where(
                TicketType.id == ticket.id,
                TicketType.held >= hold.qty,
                TicketType.sold + hold.qty <= TicketType.capacity,
            )
            .values(
                held=TicketType.held - hold.qty,
                sold=TicketType.sold + hold.qty,
            )
            .returning(TicketType.id)
        ).scalar_one_or_none()

        if updated_id is None:
            raise RuntimeError(
                "Inventory invariant failed during paid booking confirmation"
            )

        hold.status = "confirmed"
        hold.closed_at = db_now

        payment.status = "captured"
        payment.provider_payment_id = payload.razorpay_payment_id
        payment.captured_at = db_now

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

        db.add_all(
            [
                AuditLog(
                    actor_id=current_user.id,
                    action="payment.captured",
                    entity="payment",
                    entity_id=str(payment.id),
                    detail={
                        "hold_id": str(hold.id),
                        "provider_order_id": payment.provider_order_id,
                        "provider_payment_id": payload.razorpay_payment_id,
                        "amount_paise": payment.amount_paise,
                        "currency": payment.currency,
                    },
                ),
                AuditLog(
                    actor_id=current_user.id,
                    action="booking.confirmed",
                    entity="booking",
                    entity_id=str(booking.id),
                    detail={
                        "hold_id": str(hold.id),
                        "ticket_type_id": str(hold.ticket_type_id),
                        "qty": hold.qty,
                        "payment_processed": True,
                        "payment_id": str(payment.id),
                    },
                ),
            ]
        )

        body = _booking_body(booking)
        _store_response(record, status.HTTP_201_CREATED, body)

        db.commit()

        return JSONResponse(
            status_code=status.HTTP_201_CREATED,
            content=body,
        )

    except Exception:
        db.rollback()
        raise
