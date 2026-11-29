
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session as SQLAlchemySession

from app.core.security import create_access_token, hash_password
from app.db import SessionLocal
from app.main import app
from app.models.event import Event
from app.models.ticket_type import TicketType
from app.models.user import User


client = TestClient(app)

TEST_RUN_ID = uuid.uuid4().hex[:12]
TEST_EMAIL_PREFIX = f"spotlyeventtest{TEST_RUN_ID}"


@pytest.fixture
def user_factory():
    """Create isolated users and clean them up after each test."""

    user_ids = []

    def create_user(role="customer"):
        user_id = uuid.uuid4()
        email = (
            f"{TEST_EMAIL_PREFIX}{uuid.uuid4().hex[:8]}@example.com"
        )

        user = User(
            id=user_id,
            email=email,
            password_hash=hash_password("TestPassword123!"),
            role=role,
        )

        with SessionLocal() as db:
            db.add(user)
            db.commit()

        user_ids.append(user_id)
        return user_id

    yield create_user

    with SessionLocal() as db:
        if user_ids:
            event_ids = select(Event.id).where(
                Event.organizer_id.in_(user_ids)
            )

            db.execute(
                delete(TicketType).where(
                    TicketType.event_id.in_(event_ids)
                )
            )

            db.execute(
                delete(Event).where(
                    Event.organizer_id.in_(user_ids)
                )
            )

            db.execute(
                delete(User).where(User.id.in_(user_ids))
            )

        db.commit()


def auth_headers(user_id):
    """Create authorization headers using a user's UUID."""

    token = create_access_token(str(user_id))

    return {
        "Authorization": f"Bearer {token}"
    }


def valid_event_payload():
    """Return a valid event creation request."""

    return {
        "title": "Spotly Test Music Festival",
        "city": "Hyderabad",
        "venue": "Test Convention Centre",
        "starts_at": (
            datetime.now(timezone.utc) + timedelta(days=30)
        ).isoformat(),
        "description": "A test event created for Phase 7.",
        "ticket_tier": {
            "name": "General Admission",
            "price_paise": 49900,
            "capacity": 120,
        },
    }


def test_organizer_can_create_event(user_factory):
    organizer_id = user_factory(role="organizer")

    response = client.post(
        "/events",
        json=valid_event_payload(),
        headers=auth_headers(organizer_id),
    )

    assert response.status_code == 201

    data = response.json()

    assert data["title"] == "Spotly Test Music Festival"
    assert data["city"] == "Hyderabad"
    assert len(data["ticket_tiers"]) == 1

    tier = data["ticket_tiers"][0]

    assert tier["name"] == "General Admission"
    assert tier["price_paise"] == 49900
    assert tier["available_quantity"] == 120
    assert tier["is_available"] is True

    assert "organizer_id" not in data
    assert "status" not in data
    assert "created_at" not in data

    assert "capacity" not in tier
    assert "held" not in tier
    assert "sold" not in tier

    with SessionLocal() as db:
        event = db.execute(
            select(Event).where(Event.id == uuid.UUID(data["id"]))
        ).scalar_one()

        assert event.organizer_id == organizer_id
        assert event.status == "draft"

        ticket = db.execute(
            select(TicketType).where(
                TicketType.event_id == event.id
            )
        ).scalar_one()

        assert ticket.name == "General Admission"
        assert ticket.price_paise == 49900
        assert ticket.capacity == 120
        assert ticket.held == 0
        assert ticket.sold == 0


def test_admin_can_create_event(user_factory):
    admin_id = user_factory(role="admin")

    response = client.post(
        "/events",
        json=valid_event_payload(),
        headers=auth_headers(admin_id),
    )

    assert response.status_code == 201

    data = response.json()

    with SessionLocal() as db:
        event = db.execute(
            select(Event).where(Event.id == uuid.UUID(data["id"]))
        ).scalar_one()

        assert event.organizer_id == admin_id
        assert event.status == "draft"


def test_customer_cannot_create_event(user_factory):
    customer_id = user_factory(role="customer")

    response = client.post(
        "/events",
        json=valid_event_payload(),
        headers=auth_headers(customer_id),
    )

    assert response.status_code == 403


def test_unauthenticated_user_cannot_create_event():
    response = client.post(
        "/events",
        json=valid_event_payload(),
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "field,value",
    [
        ("organizer_id", str(uuid.uuid4())),
        ("status", "published"),
        ("held", 10),
        ("sold", 10),
    ],
)
def test_server_controlled_fields_are_rejected(
    user_factory,
    field,
    value,
):
    organizer_id = user_factory(role="organizer")
    payload = valid_event_payload()
    payload[field] = value

    response = client.post(
        "/events",
        json=payload,
        headers=auth_headers(organizer_id),
    )

    assert response.status_code == 422


def test_naive_event_datetime_is_rejected(user_factory):
    organizer_id = user_factory(role="organizer")
    payload = valid_event_payload()

    payload["starts_at"] = (
        datetime.now() + timedelta(days=30)
    ).isoformat()

    response = client.post(
        "/events",
        json=payload,
        headers=auth_headers(organizer_id),
    )

    assert response.status_code == 422


def test_past_event_datetime_is_rejected(user_factory):
    organizer_id = user_factory(role="organizer")
    payload = valid_event_payload()

    payload["starts_at"] = (
        datetime.now(timezone.utc) - timedelta(days=1)
    ).isoformat()

    response = client.post(
        "/events",
        json=payload,
        headers=auth_headers(organizer_id),
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "field,value",
    [
        ("price_paise", -1),
        ("price_paise", True),
        ("price_paise", 49900.0),
        ("capacity", 0),
        ("capacity", True),
        ("capacity", 120.0),
    ],
)
def test_invalid_ticket_values_are_rejected(
    user_factory,
    field,
    value,
):
    organizer_id = user_factory(role="organizer")
    payload = valid_event_payload()

    payload["ticket_tier"][field] = value

    response = client.post(
        "/events",
        json=payload,
        headers=auth_headers(organizer_id),
    )

    assert response.status_code == 422


def test_empty_event_title_is_rejected(user_factory):
    organizer_id = user_factory(role="organizer")
    payload = valid_event_payload()

    payload["title"] = "   "

    response = client.post(
        "/events",
        json=payload,
        headers=auth_headers(organizer_id),
    )

    assert response.status_code == 422


def test_event_creation_rolls_back_if_ticket_creation_fails(
    user_factory,
    monkeypatch,
):
    organizer_id = user_factory(role="organizer")
    payload = valid_event_payload()

    original_commit = SQLAlchemySession.commit

    def failing_commit(self):
        if any(
            isinstance(item, TicketType)
            for item in self.new
        ):
            raise RuntimeError(
                "Simulated ticket-tier creation failure"
            )

        return original_commit(self)

    monkeypatch.setattr(
        SQLAlchemySession,
        "commit",
        failing_commit,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated ticket-tier creation failure",
    ):
        client.post(
            "/events",
            json=payload,
            headers=auth_headers(organizer_id),
        )

    with SessionLocal() as db:
        event = db.scalar(
            select(Event).where(
                Event.organizer_id == organizer_id,
                Event.title == payload["title"],
            )
        )

        assert event is None
def test_description_exceeding_max_length_is_rejected(user_factory):
    organizer_id = user_factory(role="organizer")
    payload = valid_event_payload()

    payload["description"] = "A" * 5001

    response = client.post(
        "/events",
        json=payload,
        headers=auth_headers(organizer_id),
    )

    assert response.status_code == 422