import uuid
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update

from app.db import SessionLocal
from app.main import app
from app.models import AuditLog, Booking, Event, Hold, IdempotencyKey, TicketType, User
from app.models.payment import Payment
from app.api import payment_orders as payment_module


PASSWORD = "Str0ng!Passw0rd#1"


@pytest.fixture()
def payment_world():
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
                delete(IdempotencyKey).where(IdempotencyKey.user_id.in_(user_ids))
            )

        if hold_ids or user_ids:
            from sqlalchemy import or_
            conditions = []
            if hold_ids:
                conditions.append(AuditLog.entity_id.in_([str(x) for x in hold_ids]))
            if user_ids:
                conditions.append(AuditLog.actor_id.in_(user_ids))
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
    email = f"payment_{uuid.uuid4().hex[:12]}@example.com"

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

    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    me = client.get("/auth/me", headers=headers)
    assert me.status_code == 200, me.text

    user_id = uuid.UUID(me.json()["id"])
    world["users"].append(user_id)

    if role != "customer":
        with SessionLocal() as db:
            db.execute(update(User).where(User.id == user_id).values(role=role))
            db.commit()

    return {"id": user_id, "headers": headers}


def make_ticket(world, organizer_id, price_paise=12500):
    with SessionLocal() as db:
        event = Event(
            organizer_id=organizer_id,
            title=f"Payment test {uuid.uuid4().hex[:8]}",
            city="Hyderabad",
            venue="Payment Test Arena",
            starts_at=datetime.now().astimezone() + timedelta(days=30),
            description="Payment order integration test",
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


class FakeRazorpayClient:
    calls = []

    def __init__(self, key_id, key_secret):
        assert key_id == "rzp_test_example"
        assert key_secret == "test_secret_value"

    def create_order(self, *, amount_paise, currency, receipt, notes):
        self.calls.append({
            "amount": amount_paise,
            "currency": currency,
            "receipt": receipt,
            "notes": notes,
        })
        return {
            "id": f"order_test_{len(self.calls)}",
            "amount": amount_paise,
            "currency": currency,
            "receipt": receipt,
            "status": "created",
        }


@pytest.fixture()
def enable_payments(monkeypatch):
    FakeRazorpayClient.calls = []
    monkeypatch.setattr(payment_module.settings, "PAYMENTS_ENABLED", True)
    monkeypatch.setattr(payment_module.settings, "RAZORPAY_KEY_ID", "rzp_test_example")
    monkeypatch.setattr(payment_module.settings, "RAZORPAY_KEY_SECRET", "test_secret_value")
    monkeypatch.setattr(payment_module, "RazorpayClient", FakeRazorpayClient)


def test_create_order_uses_database_price_and_reuses_existing_order(
    payment_world, enable_payments
):
    organizer = make_user(payment_world, "organizer")
    customer = make_user(payment_world)
    ticket_id = make_ticket(payment_world, organizer["id"], price_paise=12500)
    hold_id = create_hold(customer["headers"], ticket_id, qty=3)

    client = TestClient(app)
    first = client.post(
        "/payments/orders",
        json={"hold_id": str(hold_id)},
        headers=customer["headers"],
    )

    assert first.status_code == 201, first.text
    body = first.json()

    assert body["amount"] == 37500
    assert body["currency"] == "INR"
    assert body["key_id"] == "rzp_test_example"
    assert body["order_id"] == "order_test_1"
    assert body["status"] == "created"
    assert len(FakeRazorpayClient.calls) == 1

    second = client.post(
        "/payments/orders",
        json={"hold_id": str(hold_id)},
        headers=customer["headers"],
    )

    assert second.status_code == 201, second.text
    assert second.json()["order_id"] == body["order_id"]
    assert len(FakeRazorpayClient.calls) == 1

    with SessionLocal() as db:
        payment = db.execute(
            select(Payment).where(Payment.hold_id == hold_id)
        ).scalar_one()
        hold = db.get(Hold, hold_id)
        ticket = db.get(TicketType, ticket_id)

        assert payment.status == "created"
        assert payment.amount_paise == 37500
        assert payment.provider_order_id == "order_test_1"
        assert hold.status == "active"
        assert (ticket.held, ticket.sold) == (3, 0)


def test_order_creation_is_disabled_by_default(payment_world, monkeypatch):
    organizer = make_user(payment_world, "organizer")
    customer = make_user(payment_world)
    ticket_id = make_ticket(payment_world, organizer["id"])
    hold_id = create_hold(customer["headers"], ticket_id)

    monkeypatch.setattr(payment_module.settings, "PAYMENTS_ENABLED", False)

    response = TestClient(app).post(
        "/payments/orders",
        json={"hold_id": str(hold_id)},
        headers=customer["headers"],
    )

    assert response.status_code == 503


def test_customer_cannot_create_order_for_another_users_hold(
    payment_world, enable_payments
):
    organizer = make_user(payment_world, "organizer")
    owner = make_user(payment_world)
    other_customer = make_user(payment_world)
    ticket_id = make_ticket(payment_world, organizer["id"])
    hold_id = create_hold(owner["headers"], ticket_id)

    response = TestClient(app).post(
        "/payments/orders",
        json={"hold_id": str(hold_id)},
        headers=other_customer["headers"],
    )

    assert response.status_code == 404
    assert FakeRazorpayClient.calls == []


def test_expired_hold_cannot_create_payment_order(
    payment_world, enable_payments
):
    organizer = make_user(payment_world, "organizer")
    customer = make_user(payment_world)
    ticket_id = make_ticket(payment_world, organizer["id"])
    hold_id = create_hold(customer["headers"], ticket_id)

    with SessionLocal() as db:
        db.execute(
            update(Hold)
            .where(Hold.id == hold_id)
            .values(expires_at=datetime.now().astimezone() - timedelta(minutes=1))
        )
        db.commit()

    response = TestClient(app).post(
        "/payments/orders",
        json={"hold_id": str(hold_id)},
        headers=customer["headers"],
    )

    assert response.status_code == 409
    assert FakeRazorpayClient.calls == []


def test_free_ticket_cannot_create_razorpay_order(
    payment_world, enable_payments
):
    organizer = make_user(payment_world, "organizer")
    customer = make_user(payment_world)
    ticket_id = make_ticket(payment_world, organizer["id"], price_paise=0)
    hold_id = create_hold(customer["headers"], ticket_id)

    response = TestClient(app).post(
        "/payments/orders",
        json={"hold_id": str(hold_id)},
        headers=customer["headers"],
    )

    assert response.status_code == 409
    assert FakeRazorpayClient.calls == []
