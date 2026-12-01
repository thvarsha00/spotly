import hashlib
import hmac
import uuid
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update, or_

from app.db import SessionLocal
from app.main import app
from app.models import (
    AuditLog,
    Booking,
    Event,
    Hold,
    IdempotencyKey,
    TicketType,
    User,
)
from app.models.payment import Payment
from app.api import payment_verify as verify_module


PASSWORD = "Str0ng!Passw0rd#1"
KEY_ID = "rzp_test_example"
KEY_SECRET = "test_secret_value"


@pytest.fixture()
def payment_verify_world():
    created = {"users": [], "events": [], "tickets": []}
    yield created

    with SessionLocal() as db:
        ticket_ids = created["tickets"]
        user_ids = created["users"]
        hold_ids = []

        if ticket_ids:
            hold_ids = list(
                db.execute(
                    select(Hold.id).where(Hold.ticket_type_id.in_(ticket_ids))
                ).scalars()
            )

        if hold_ids:
            db.execute(delete(Payment).where(Payment.hold_id.in_(hold_ids)))
            db.execute(delete(Booking).where(Booking.hold_id.in_(hold_ids)))

        if user_ids:
            db.execute(
                delete(IdempotencyKey).where(
                    IdempotencyKey.user_id.in_(user_ids)
                )
            )

        conditions = []
        if hold_ids:
            conditions.append(
                AuditLog.entity_id.in_([str(value) for value in hold_ids])
            )
        if user_ids:
            conditions.append(AuditLog.actor_id.in_(user_ids))

        if conditions:
            db.execute(delete(AuditLog).where(or_(*conditions)))

        if ticket_ids:
            db.execute(delete(Hold).where(Hold.ticket_type_id.in_(ticket_ids)))
            db.execute(delete(TicketType).where(TicketType.id.in_(ticket_ids)))

        if created["events"]:
            db.execute(delete(Event).where(Event.id.in_(created["events"])))

        if user_ids:
            db.execute(delete(User).where(User.id.in_(user_ids)))

        db.commit()


def make_user(world, role="customer"):
    client = TestClient(app)
    email = f"verify_{uuid.uuid4().hex[:12]}@example.com"

    response = client.post(
        "/auth/register",
        json={"email": email, "password": PASSWORD},
    )
    assert response.status_code == 201, response.text

    response = client.post(
        "/auth/login",
        json={"email": email, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text

    headers = {
        "Authorization": f"Bearer {response.json()['access_token']}"
    }

    me = client.get("/auth/me", headers=headers)
    assert me.status_code == 200, me.text

    user_id = uuid.UUID(me.json()["id"])
    world["users"].append(user_id)

    if role != "customer":
        with SessionLocal() as db:
            db.execute(
                update(User).where(User.id == user_id).values(role=role)
            )
            db.commit()

    return {"id": user_id, "headers": headers}


def make_ticket(world, organizer_id, price_paise=12500):
    with SessionLocal() as db:
        event = Event(
            organizer_id=organizer_id,
            title=f"Verify test {uuid.uuid4().hex[:8]}",
            city="Hyderabad",
            venue="Verification Test Arena",
            starts_at=datetime.now().astimezone() + timedelta(days=30),
            description="Payment verification integration test",
            status="published",
        )
        db.add(event)
        db.flush()

        ticket = TicketType(
            event_id=event.id,
            name="General Admission",
            price_paise=price_paise,
            capacity=50,
            held=0,
            sold=0,
        )
        db.add(ticket)
        db.commit()

        world["events"].append(event.id)
        world["tickets"].append(ticket.id)
        return ticket.id


def create_hold(headers, ticket_id, qty=2):
    response = TestClient(app).post(
        "/holds",
        json={"ticket_type_id": str(ticket_id), "qty": qty},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return uuid.UUID(response.json()["id"])


class FakeVerificationRazorpayClient:
    payment_response = None
    calls = []

    def __init__(self, key_id, key_secret):
        assert key_id == KEY_ID
        assert key_secret == KEY_SECRET

    def fetch_payment(self, payment_id):
        self.calls.append(payment_id)
        assert self.payment_response is not None
        return dict(self.payment_response)


@pytest.fixture()
def enable_payment_verification(monkeypatch):
    FakeVerificationRazorpayClient.calls = []
    FakeVerificationRazorpayClient.payment_response = None

    monkeypatch.setattr(
        verify_module.settings, "PAYMENTS_ENABLED", True
    )
    monkeypatch.setattr(
        verify_module.settings, "RAZORPAY_KEY_ID", KEY_ID
    )
    monkeypatch.setattr(
        verify_module.settings, "RAZORPAY_KEY_SECRET", KEY_SECRET
    )
    monkeypatch.setattr(
        verify_module, "RazorpayClient", FakeVerificationRazorpayClient
    )


def create_payment(hold_id, user_id, amount_paise):
    order_id = f"order_test_{uuid.uuid4().hex[:16]}"
    payment_id = f"pay_test_{uuid.uuid4().hex[:16]}"

    with SessionLocal() as db:
        payment = Payment(
            hold_id=hold_id,
            user_id=user_id,
            receipt=f"spotly_{uuid.uuid4().hex}",
            provider_order_id=order_id,
            amount_paise=amount_paise,
            currency="INR",
            status="created",
        )
        db.add(payment)
        db.commit()

    return order_id, payment_id


def make_signature(order_id, payment_id):
    message = f"{order_id}|{payment_id}".encode("utf-8")
    return hmac.new(
        KEY_SECRET.encode("utf-8"),
        message,
        hashlib.sha256,
    ).hexdigest()


def prepare_provider_payment(order_id, payment_id, amount_paise):
    FakeVerificationRazorpayClient.payment_response = {
        "id": payment_id,
        "order_id": order_id,
        "amount": amount_paise,
        "currency": "INR",
        "status": "captured",
        "captured": True,
    }


def verify_request(headers, hold_id, order_id, payment_id, key="verify-key-1"):
    return TestClient(app).post(
        "/payments/verify",
        json={
            "hold_id": str(hold_id),
            "razorpay_order_id": order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": make_signature(order_id, payment_id),
        },
        headers={
            **headers,
            "Idempotency-Key": key,
        },
    )


def test_successful_payment_verification_confirms_booking(
    payment_verify_world, enable_payment_verification
):
    organizer = make_user(payment_verify_world, "organizer")
    customer = make_user(payment_verify_world)
    ticket_id = make_ticket(
        payment_verify_world, organizer["id"], price_paise=12500
    )
    hold_id = create_hold(customer["headers"], ticket_id, qty=3)

    order_id, payment_id = create_payment(
        hold_id, customer["id"], amount_paise=37500
    )
    prepare_provider_payment(order_id, payment_id, 37500)

    response = verify_request(
        customer["headers"], hold_id, order_id, payment_id
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["hold_id"] == str(hold_id)
    assert body["qty"] == 3
    assert body["status"] == "confirmed"

    with SessionLocal() as db:
        hold = db.get(Hold, hold_id)
        ticket = db.get(TicketType, ticket_id)
        payment = db.execute(
            select(Payment).where(Payment.hold_id == hold_id)
        ).scalar_one()
        booking = db.execute(
            select(Booking).where(Booking.hold_id == hold_id)
        ).scalar_one()

        assert hold.status == "confirmed"
        assert (ticket.held, ticket.sold) == (0, 3)
        assert payment.status == "captured"
        assert payment.provider_payment_id == payment_id
        assert booking.status == "confirmed"

    assert len(FakeVerificationRazorpayClient.calls) == 1


def test_invalid_signature_is_rejected_without_provider_call(
    payment_verify_world, enable_payment_verification
):
    organizer = make_user(payment_verify_world, "organizer")
    customer = make_user(payment_verify_world)
    ticket_id = make_ticket(payment_verify_world, organizer["id"])
    hold_id = create_hold(customer["headers"], ticket_id)

    order_id, payment_id = create_payment(
        hold_id, customer["id"], amount_paise=25000
    )

    response = TestClient(app).post(
        "/payments/verify",
        json={
            "hold_id": str(hold_id),
            "razorpay_order_id": order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": "0" * 64,
        },
        headers={
            **customer["headers"],
            "Idempotency-Key": "invalid-signature-key",
        },
    )

    assert response.status_code == 400
    assert FakeVerificationRazorpayClient.calls == []

    with SessionLocal() as db:
        payment = db.execute(
            select(Payment).where(Payment.hold_id == hold_id)
        ).scalar_one()
        ticket = db.get(TicketType, ticket_id)
        hold = db.get(Hold, hold_id)

        assert payment.status == "created"
        assert hold.status == "active"
        assert (ticket.held, ticket.sold) == (2, 0)


def test_amount_mismatch_does_not_confirm_booking(
    payment_verify_world, enable_payment_verification
):
    organizer = make_user(payment_verify_world, "organizer")
    customer = make_user(payment_verify_world)
    ticket_id = make_ticket(payment_verify_world, organizer["id"])
    hold_id = create_hold(customer["headers"], ticket_id, qty=2)

    order_id, payment_id = create_payment(
        hold_id, customer["id"], amount_paise=25000
    )
    prepare_provider_payment(order_id, payment_id, 1)

    response = verify_request(
        customer["headers"], hold_id, order_id, payment_id
    )

    assert response.status_code == 409

    with SessionLocal() as db:
        payment = db.execute(
            select(Payment).where(Payment.hold_id == hold_id)
        ).scalar_one()
        hold = db.get(Hold, hold_id)
        ticket = db.get(TicketType, ticket_id)
        bookings = list(
            db.execute(
                select(Booking).where(Booking.hold_id == hold_id)
            ).scalars()
        )

        assert payment.status == "created"
        assert hold.status == "active"
        assert (ticket.held, ticket.sold) == (2, 0)
        assert bookings == []


def test_expired_hold_after_capture_requires_manual_refund_review(
    payment_verify_world, enable_payment_verification
):
    organizer = make_user(payment_verify_world, "organizer")
    customer = make_user(payment_verify_world)
    ticket_id = make_ticket(payment_verify_world, organizer["id"])
    hold_id = create_hold(customer["headers"], ticket_id, qty=2)

    order_id, payment_id = create_payment(
        hold_id, customer["id"], amount_paise=25000
    )
    prepare_provider_payment(order_id, payment_id, 25000)

    with SessionLocal() as db:
        db.execute(
            update(Hold)
            .where(Hold.id == hold_id)
            .values(
                expires_at=datetime.now().astimezone() - timedelta(minutes=1)
            )
        )
        db.commit()

    response = verify_request(
        customer["headers"], hold_id, order_id, payment_id
    )

    assert response.status_code == 409
    assert "Manual refund review" in response.json()["detail"]

    with SessionLocal() as db:
        payment = db.execute(
            select(Payment).where(Payment.hold_id == hold_id)
        ).scalar_one()
        hold = db.get(Hold, hold_id)
        ticket = db.get(TicketType, ticket_id)
        bookings = list(
            db.execute(
                select(Booking).where(Booking.hold_id == hold_id)
            ).scalars()
        )

        assert payment.status == "refund_pending"
        assert payment.provider_payment_id == payment_id
        assert hold.status == "expired"
        assert (ticket.held, ticket.sold) == (0, 0)
        assert bookings == []


def test_repeated_verification_replays_same_booking(
    payment_verify_world, enable_payment_verification
):
    organizer = make_user(payment_verify_world, "organizer")
    customer = make_user(payment_verify_world)
    ticket_id = make_ticket(payment_verify_world, organizer["id"])
    hold_id = create_hold(customer["headers"], ticket_id, qty=2)

    order_id, payment_id = create_payment(
        hold_id, customer["id"], amount_paise=25000
    )
    prepare_provider_payment(order_id, payment_id, 25000)

    first = verify_request(
        customer["headers"],
        hold_id,
        order_id,
        payment_id,
        key="same-verification-key",
    )
    second = verify_request(
        customer["headers"],
        hold_id,
        order_id,
        payment_id,
        key="same-verification-key",
    )

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert second.json() == first.json()

    with SessionLocal() as db:
        bookings = list(
            db.execute(
                select(Booking).where(Booking.hold_id == hold_id)
            ).scalars()
        )
        ticket = db.get(TicketType, ticket_id)

        assert len(bookings) == 1
        assert (ticket.held, ticket.sold) == (0, 2)

