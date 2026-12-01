"""Integration tests for booking confirmation using real PostgreSQL."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, text, update

from app.db import SessionLocal
from app.main import app
from app.models import (
    AuditLog,
    Booking,
    Event,
    Hold,
    IdempotencyKey,
    Payment,
    TicketType,
    User,
)

PASSWORD = "Str0ng!Passw0rd#1"


@pytest.fixture()
def world():
    created = {"users": [], "events": [], "tickets": []}
    yield created

    with SessionLocal() as db:
        ticket_ids = created["tickets"]
        user_ids = created["users"]

        hold_ids = [
            str(hid)
            for hid in db.execute(
                select(Hold.id).where(Hold.ticket_type_id.in_(ticket_ids))
            ).scalars()
        ] if ticket_ids else []

        booking_ids = [
            str(bid)
            for bid in db.execute(
                select(Booking.id).where(Booking.hold_id.in_(
                    [uuid.UUID(hid) for hid in hold_ids]
                ))
            ).scalars()
        ] if hold_ids else []

        audit_entity_ids = hold_ids + booking_ids

        if audit_entity_ids or user_ids:
            conditions = []
            if audit_entity_ids:
                conditions.append(AuditLog.entity_id.in_(audit_entity_ids))
            if user_ids:
                conditions.append(AuditLog.actor_id.in_(user_ids))

            from sqlalchemy import or_
            db.execute(delete(AuditLog).where(or_(*conditions)))

        if hold_ids:
            db.execute(
                delete(Payment).where(
                    Payment.hold_id.in_(
                        [uuid.UUID(hid) for hid in hold_ids]
                    )
                )
            )

        if user_ids:
            db.execute(
                delete(Booking).where(Booking.user_id.in_(user_ids))
            )
            db.execute(
                delete(IdempotencyKey).where(
                    IdempotencyKey.user_id.in_(user_ids)
                )
            )

        if ticket_ids:
            db.execute(
                delete(Hold).where(Hold.ticket_type_id.in_(ticket_ids))
            )
            db.execute(
                delete(TicketType).where(TicketType.id.in_(ticket_ids))
            )

        if created["events"]:
            db.execute(
                delete(Event).where(Event.id.in_(created["events"]))
            )

        if user_ids:
            db.execute(delete(User).where(User.id.in_(user_ids)))

        db.commit()


def _make_user(world, role="customer"):
    email = f"booking_{uuid.uuid4().hex[:12]}@example.com"
    client = TestClient(app)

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

    token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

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


def _make_ticket(world, organizer_id, capacity=50):
    with SessionLocal() as db:
        event = Event(
            organizer_id=organizer_id,
            title=f"Booking test {uuid.uuid4().hex[:8]}",
            city="Hyderabad",
            venue="Test Arena",
            starts_at=datetime.now().astimezone() + timedelta(days=30),
            description="Booking integration test",
            status="published",
        )
        db.add(event)
        db.flush()

        ticket = TicketType(
            event_id=event.id,
            name="General Admission",
            price_paise=1000,
            capacity=capacity,
            held=0,
            sold=0,
        )
        db.add(ticket)
        db.commit()

        world["events"].append(event.id)
        world["tickets"].append(ticket.id)
        return ticket.id


def _create_hold(headers, ticket_id, qty=2):
    return TestClient(app).post(
        "/holds",
        json={"ticket_type_id": str(ticket_id), "qty": qty},
        headers=headers,
    )


def _confirm(headers, hold_id, key):
    return TestClient(app).post(
        "/bookings/confirm",
        json={"hold_id": str(hold_id)},
        headers={**headers, "Idempotency-Key": key},
    )


def _counters(ticket_id):
    with SessionLocal() as db:
        ticket = db.get(TicketType, ticket_id)
        return ticket.held, ticket.sold, ticket.capacity


def _hold_status(hold_id):
    with SessionLocal() as db:
        return db.get(Hold, hold_id).status


def _booking_count(hold_id):
    with SessionLocal() as db:
        return db.scalar(
            select(func.count()).select_from(Booking).where(
                Booking.hold_id == hold_id
            )
        )


@pytest.fixture()
def setup(world):
    organizer = _make_user(world, "organizer")
    customer = _make_user(world)
    ticket_id = _make_ticket(world, organizer["id"])
    return world, organizer, customer, ticket_id


def test_confirm_booking_success_and_inventory_conversion(setup):
    _, _, customer, ticket_id = setup

    hold_response = _create_hold(customer["headers"], ticket_id, 3)
    assert hold_response.status_code == 201, hold_response.text
    hold_id = uuid.UUID(hold_response.json()["id"])

    assert _counters(ticket_id) == (3, 0, 50)

    response = _confirm(customer["headers"], hold_id, "booking-success-1")

    assert response.status_code == 201, response.text
    body = response.json()

    assert body["hold_id"] == str(hold_id)
    assert body["ticket_type_id"] == str(ticket_id)
    assert body["qty"] == 3
    assert body["status"] == "confirmed"

    assert _hold_status(hold_id) == "confirmed"
    assert _counters(ticket_id) == (0, 3, 50)
    assert _booking_count(hold_id) == 1

    with SessionLocal() as db:
        logs = db.execute(
            select(AuditLog).where(
                AuditLog.entity == "booking",
                AuditLog.entity_id == body["id"],
            )
        ).scalars().all()

        assert len(logs) == 1
        assert logs[0].action == "booking.confirmed"
        assert logs[0].detail["payment_processed"] is False


def test_same_idempotency_key_replays_original_response(setup):
    _, _, customer, ticket_id = setup

    hold_response = _create_hold(customer["headers"], ticket_id, 2)
    hold_id = uuid.UUID(hold_response.json()["id"])

    first = _confirm(customer["headers"], hold_id, "replay-key-1")
    second = _confirm(customer["headers"], hold_id, "replay-key-1")

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert second.json() == first.json()

    assert _counters(ticket_id) == (0, 2, 50)
    assert _booking_count(hold_id) == 1


def test_same_idempotency_key_with_different_hold_returns_409(setup):
    _, _, customer, ticket_id = setup

    first_hold = _create_hold(customer["headers"], ticket_id, 2)
    second_hold = _create_hold(customer["headers"], ticket_id, 3)

    first_id = uuid.UUID(first_hold.json()["id"])
    second_id = uuid.UUID(second_hold.json()["id"])

    first = _confirm(customer["headers"], first_id, "reused-key-1")
    second = _confirm(customer["headers"], second_id, "reused-key-1")

    assert first.status_code == 201, first.text
    assert second.status_code == 409

    assert _hold_status(first_id) == "confirmed"
    assert _hold_status(second_id) == "active"
    assert _counters(ticket_id) == (3, 2, 50)


def test_same_hold_with_different_idempotency_key_returns_409(setup):
    _, _, customer, ticket_id = setup

    hold_response = _create_hold(customer["headers"], ticket_id, 2)
    hold_id = uuid.UUID(hold_response.json()["id"])

    first = _confirm(customer["headers"], hold_id, "different-key-a")
    second = _confirm(customer["headers"], hold_id, "different-key-b")

    assert first.status_code == 201, first.text
    assert second.status_code == 409

    assert _booking_count(hold_id) == 1
    assert _counters(ticket_id) == (0, 2, 50)


def test_expired_hold_releases_inventory_and_replays_409(setup):
    _, _, customer, ticket_id = setup

    hold_response = _create_hold(customer["headers"], ticket_id, 3)
    hold_id = uuid.UUID(hold_response.json()["id"])

    with SessionLocal() as db:
        db.execute(
            update(Hold)
            .where(Hold.id == hold_id)
            .values(
                expires_at=text(
                    "clock_timestamp() - interval '1 minute'"
                )
            )
        )
        db.commit()

    first = _confirm(customer["headers"], hold_id, "expired-key-1")

    assert first.status_code == 409
    assert first.json()["detail"] == "Hold has expired"

    assert _hold_status(hold_id) == "expired"
    assert _counters(ticket_id) == (0, 0, 50)
    assert _booking_count(hold_id) == 0

    second = _confirm(customer["headers"], hold_id, "expired-key-1")

    assert second.status_code == 409
    assert second.json() == first.json()
    assert _counters(ticket_id) == (0, 0, 50)


def test_unauthenticated_confirmation_returns_401(setup):
    _, _, _, ticket_id = setup
    assert _confirm({}, uuid.uuid4(), "unauthenticated-key").status_code == 401


@pytest.mark.parametrize("role", ["organizer", "admin"])
def test_non_customer_cannot_confirm_booking(world, role):
    organizer = _make_user(world, "organizer")
    other = _make_user(world, role)
    customer = _make_user(world)
    ticket_id = _make_ticket(world, organizer["id"])

    hold_response = _create_hold(customer["headers"], ticket_id, 2)
    hold_id = uuid.UUID(hold_response.json()["id"])

    response = _confirm(other["headers"], hold_id, f"role-key-{role}")

    assert response.status_code == 403
    assert _hold_status(hold_id) == "active"
    assert _counters(ticket_id) == (2, 0, 50)


def test_missing_idempotency_key_returns_422(setup):
    _, _, customer, _ = setup

    response = TestClient(app).post(
        "/bookings/confirm",
        json={"hold_id": str(uuid.uuid4())},
        headers=customer["headers"],
    )

    assert response.status_code == 422


def test_blank_idempotency_key_returns_422(setup):
    _, _, customer, _ = setup

    response = _confirm(customer["headers"], uuid.uuid4(), "   ")

    assert response.status_code == 422


def test_concurrent_duplicate_confirmation_creates_one_booking(setup):
    _, _, customer, ticket_id = setup

    hold_response = _create_hold(customer["headers"], ticket_id, 4)
    hold_id = uuid.UUID(hold_response.json()["id"])

    def send_confirmation(_):
        return _confirm(
            customer["headers"],
            hold_id,
            "concurrent-duplicate-key",
        )

    with ThreadPoolExecutor(max_workers=8) as executor:
        responses = list(executor.map(send_confirmation, range(8)))

    assert all(response.status_code == 201 for response in responses), [
        (response.status_code, response.text) for response in responses
    ]

    response_bodies = [response.json() for response in responses]
    assert all(body == response_bodies[0] for body in response_bodies)

    assert _booking_count(hold_id) == 1
    assert _counters(ticket_id) == (0, 4, 50)

def test_nonexistent_hold_returns_404_without_creating_idempotency_record(setup):
    _, _, customer, _ = setup
    missing_hold_id = uuid.uuid4()
    key = "missing-hold-key"

    response = _confirm(customer["headers"], missing_hold_id, key)

    assert response.status_code == 404, response.text
    assert response.json()["detail"] == "Hold not found"

    with SessionLocal() as db:
        record_count = db.scalar(
            select(func.count())
            .select_from(IdempotencyKey)
            .where(
                IdempotencyKey.user_id == customer["id"],
                IdempotencyKey.key == key,
            )
        )

    assert record_count == 0


def test_cannot_confirm_another_customers_hold(setup, world):
    _, _, owner, ticket_id = setup
    intruder = _make_user(world)

    hold_response = _create_hold(owner["headers"], ticket_id, 2)
    assert hold_response.status_code == 201, hold_response.text
    hold_id = uuid.UUID(hold_response.json()["id"])

    key = "another-customers-hold"
    response = _confirm(intruder["headers"], hold_id, key)

    assert response.status_code == 404, response.text
    assert response.json()["detail"] == "Hold not found"

    assert _hold_status(hold_id) == "active"
    assert _counters(ticket_id) == (2, 0, 50)
    assert _booking_count(hold_id) == 0

    with SessionLocal() as db:
        record_count = db.scalar(
            select(func.count())
            .select_from(IdempotencyKey)
            .where(
                IdempotencyKey.user_id == intruder["id"],
                IdempotencyKey.key == key,
            )
        )

    assert record_count == 0


# ---------------------------------------------------------------------------
# Booking account: history and cancellation tests
# ---------------------------------------------------------------------------

def test_customer_can_view_only_their_own_booking_history(setup, world):
    _, _, owner, ticket_id = setup
    other = _make_user(world)

    owner_hold = _create_hold(owner["headers"], ticket_id, 2)
    assert owner_hold.status_code == 201, owner_hold.text
    owner_hold_id = uuid.UUID(owner_hold.json()["id"])

    confirmed = _confirm(
        owner["headers"],
        owner_hold_id,
        "history-owner-confirm",
    )
    assert confirmed.status_code == 201, confirmed.text

    other_hold = _create_hold(other["headers"], ticket_id, 1)
    assert other_hold.status_code == 201, other_hold.text

    response = TestClient(app).get(
        "/bookings/me",
        headers=owner["headers"],
    )

    assert response.status_code == 200, response.text
    body = response.json()

    assert len(body["holds"]) == 1
    assert len(body["bookings"]) == 1

    assert body["holds"][0]["id"] == str(owner_hold_id)
    assert body["holds"][0]["status"] == "confirmed"

    assert body["bookings"][0]["id"] == confirmed.json()["id"]
    assert body["bookings"][0]["status"] == "confirmed"
    assert body["bookings"][0]["event_title"]


def test_unauthenticated_user_cannot_access_booking_account(setup):
    _, _, _, _ = setup
    client = TestClient(app)

    history = client.get("/bookings/me")
    cancellation = client.delete(
        f"/bookings/{uuid.uuid4()}"
    )

    assert history.status_code == 401
    assert cancellation.status_code == 401


@pytest.mark.parametrize("role", ["organizer", "admin"])
def test_non_customer_cannot_access_booking_account(world, role):
    user = _make_user(world, role)

    client = TestClient(app)

    history = client.get(
        "/bookings/me",
        headers=user["headers"],
    )
    cancellation = client.delete(
        f"/bookings/{uuid.uuid4()}",
        headers=user["headers"],
    )

    assert history.status_code == 403
    assert cancellation.status_code == 403


def test_customer_can_cancel_booking_and_restore_inventory_once(setup):
    _, _, customer, ticket_id = setup

    hold_response = _create_hold(customer["headers"], ticket_id, 3)
    assert hold_response.status_code == 201, hold_response.text

    hold_id = uuid.UUID(hold_response.json()["id"])

    confirmation = _confirm(
        customer["headers"],
        hold_id,
        "cancel-booking-confirm",
    )
    assert confirmation.status_code == 201, confirmation.text

    booking_id = confirmation.json()["id"]

    assert _counters(ticket_id) == (0, 3, 50)

    client = TestClient(app)

    first = client.delete(
        f"/bookings/{booking_id}",
        headers=customer["headers"],
    )

    assert first.status_code == 200, first.text
    assert first.json()["status"] == "cancelled"
    assert first.json()["cancelled_at"] is not None

    assert _counters(ticket_id) == (0, 0, 50)

    second = client.delete(
        f"/bookings/{booking_id}",
        headers=customer["headers"],
    )

    assert second.status_code == 200, second.text
    assert second.json() == first.json()

    # Repeated cancellation must not restore inventory a second time.
    assert _counters(ticket_id) == (0, 0, 50)

    with SessionLocal() as db:
        logs = db.execute(
            select(AuditLog).where(
                AuditLog.entity == "booking",
                AuditLog.entity_id == booking_id,
                AuditLog.action == "booking.cancelled",
            )
        ).scalars().all()

        assert len(logs) == 1
        assert logs[0].detail["inventory_restored"] is True
        assert logs[0].detail["refund_processed"] is False


def test_customer_cannot_cancel_another_customers_booking(setup, world):
    _, _, owner, ticket_id = setup
    intruder = _make_user(world)

    hold_response = _create_hold(owner["headers"], ticket_id, 2)
    assert hold_response.status_code == 201, hold_response.text

    hold_id = uuid.UUID(hold_response.json()["id"])

    confirmation = _confirm(
        owner["headers"],
        hold_id,
        "cancel-owner-confirm",
    )
    assert confirmation.status_code == 201, confirmation.text

    booking_id = confirmation.json()["id"]

    response = TestClient(app).delete(
        f"/bookings/{booking_id}",
        headers=intruder["headers"],
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Booking not found"

    assert _counters(ticket_id) == (0, 2, 50)

    with SessionLocal() as db:
        booking = db.get(Booking, uuid.UUID(booking_id))
        assert booking.status == "confirmed"
        assert booking.cancelled_at is None


def test_concurrent_duplicate_cancellation_restores_inventory_once(setup):
    _, _, customer, ticket_id = setup

    hold_response = _create_hold(customer["headers"], ticket_id, 4)
    assert hold_response.status_code == 201, hold_response.text

    hold_id = uuid.UUID(hold_response.json()["id"])

    confirmation = _confirm(
        customer["headers"],
        hold_id,
        "concurrent-cancel-confirm",
    )
    assert confirmation.status_code == 201, confirmation.text

    booking_id = confirmation.json()["id"]

    def cancel_booking(_):
        return TestClient(app).delete(
            f"/bookings/{booking_id}",
            headers=customer["headers"],
        )

    with ThreadPoolExecutor(max_workers=5) as executor:
        responses = list(executor.map(cancel_booking, range(5)))

    assert all(response.status_code == 200 for response in responses), [
        (response.status_code, response.text)
        for response in responses
    ]

    bodies = [response.json() for response in responses]

    assert all(body == bodies[0] for body in bodies)
    assert bodies[0]["status"] == "cancelled"

    assert _counters(ticket_id) == (0, 0, 50)

    with SessionLocal() as db:
        audit_count = db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(
                AuditLog.entity == "booking",
                AuditLog.entity_id == booking_id,
                AuditLog.action == "booking.cancelled",
            )
        )

        assert audit_count == 1

# ---------------------------------------------------------------------------
# Payment safety regression tests
# ---------------------------------------------------------------------------

def test_paid_ticket_cannot_use_direct_confirmation_when_payments_enabled(
    setup, monkeypatch
):
    _, _, customer, ticket_id = setup
    monkeypatch.setattr("app.api.bookings.settings.PAYMENTS_ENABLED", True)

    hold_response = _create_hold(customer["headers"], ticket_id, 2)
    assert hold_response.status_code == 201, hold_response.text
    hold_id = uuid.UUID(hold_response.json()["id"])

    response = _confirm(
        customer["headers"],
        hold_id,
        "paid-direct-confirm-blocked",
    )

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == (
        "Paid tickets must be confirmed through payment verification"
    )
    assert _hold_status(hold_id) == "active"
    assert _counters(ticket_id) == (2, 0, 50)
    assert _booking_count(hold_id) == 0


def test_free_ticket_can_use_direct_confirmation_when_payments_enabled(
    setup, monkeypatch
):
    _, _, customer, ticket_id = setup
    monkeypatch.setattr("app.api.bookings.settings.PAYMENTS_ENABLED", True)

    with SessionLocal() as db:
        db.execute(
            update(TicketType)
            .where(TicketType.id == ticket_id)
            .values(price_paise=0)
        )
        db.commit()

    hold_response = _create_hold(customer["headers"], ticket_id, 2)
    assert hold_response.status_code == 201, hold_response.text
    hold_id = uuid.UUID(hold_response.json()["id"])

    response = _confirm(
        customer["headers"],
        hold_id,
        "free-direct-confirm-allowed",
    )

    assert response.status_code == 201, response.text
    assert response.json()["status"] == "confirmed"
    assert _hold_status(hold_id) == "confirmed"
    assert _counters(ticket_id) == (0, 2, 50)
    assert _booking_count(hold_id) == 1


@pytest.mark.parametrize("payment_status", ["captured", "refund_pending"])
def test_paid_booking_cannot_be_cancelled_without_refund_processing(
    setup, payment_status
):
    _, _, customer, ticket_id = setup

    hold_response = _create_hold(customer["headers"], ticket_id, 2)
    assert hold_response.status_code == 201, hold_response.text
    hold_id = uuid.UUID(hold_response.json()["id"])

    confirmation = _confirm(
        customer["headers"],
        hold_id,
        f"paid-cancel-confirm-{payment_status}",
    )
    assert confirmation.status_code == 201, confirmation.text
    booking_id = uuid.UUID(confirmation.json()["id"])

    with SessionLocal() as db:
        db.add(
            Payment(
                hold_id=hold_id,
                user_id=customer["id"],
                receipt=f"t_{uuid.uuid4().hex[:32]}",
                amount_paise=2000,
                currency="INR",
                status=payment_status,
                provider_payment_id=f"pay_test_{uuid.uuid4().hex}",
            )
        )
        db.commit()

    response = TestClient(app).delete(
        f"/bookings/{booking_id}",
        headers=customer["headers"],
    )

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == (
        "Paid booking cancellation is unavailable until "
        "refund processing is implemented."
    )
    assert _counters(ticket_id) == (0, 2, 50)

    with SessionLocal() as db:
        booking = db.get(Booking, booking_id)
        assert booking.status == "confirmed"
        assert booking.cancelled_at is None


