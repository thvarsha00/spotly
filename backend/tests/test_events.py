import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.db import SessionLocal
from app.main import app
from app.models.event import Event
from app.models.ticket_type import TicketType

client = TestClient(app)


@pytest.fixture
def event_factory():
    """Create isolated event records and remove only those records afterward."""
    event_ids = []
    ticket_type_ids = []

    def create_event(
        status="published",
        starts_at=None,
        capacity=100,
        held=10,
        sold=20,
    ):
        event_id = uuid.uuid4()
        ticket_type_id = uuid.uuid4()

        event = Event(
            id=event_id,
            title=f"Test Event {event_id.hex[:8]}",
            city="Hyderabad",
            venue="Test Venue",
            starts_at=starts_at or datetime.now(timezone.utc) + timedelta(days=10),
            description="Isolated event test data",
            status=status,
        )

        tier = TicketType(
            id=ticket_type_id,
            event_id=event_id,
            name="General",
            price_paise=49900,
            capacity=capacity,
            held=held,
            sold=sold,
        )

        with SessionLocal() as db:
            db.add(event)
            db.add(tier)
            db.commit()

        event_ids.append(event_id)
        ticket_type_ids.append(ticket_type_id)

        return event_id, ticket_type_id

    yield create_event

    with SessionLocal() as db:
        if ticket_type_ids:
            db.execute(
                delete(TicketType).where(TicketType.id.in_(ticket_type_ids))
            )
        if event_ids:
            db.execute(
                delete(Event).where(Event.id.in_(event_ids))
            )
        db.commit()


def test_list_events_is_public(event_factory):
    event_id, _ = event_factory()

    response = client.get("/events")

    assert response.status_code == 200
    data = response.json()

    assert "total" in data
    assert "limit" in data
    assert "offset" in data
    assert "items" in data
    assert any(item["id"] == str(event_id) for item in data["items"])


def test_list_events_returns_only_published(event_factory):
    published_id, _ = event_factory(status="published")
    draft_id, _ = event_factory(status="draft")

    response = client.get("/events")

    assert response.status_code == 200
    returned_ids = {item["id"] for item in response.json()["items"]}

    assert str(published_id) in returned_ids
    assert str(draft_id) not in returned_ids


def test_get_published_event(event_factory):
    event_id, _ = event_factory()

    response = client.get(f"/events/{event_id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(event_id)
    assert "ticket_tiers" in response.json()


def test_draft_event_returns_404(event_factory):
    event_id, _ = event_factory(status="draft")

    response = client.get(f"/events/{event_id}")

    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"


def test_nonexistent_event_returns_404():
    response = client.get(f"/events/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"


def test_invalid_event_uuid_returns_422():
    response = client.get("/events/not-a-valid-uuid")

    assert response.status_code == 422


def test_ticket_availability_is_exact(event_factory):
    event_id, _ = event_factory(capacity=100, held=15, sold=25)

    response = client.get(f"/events/{event_id}")

    assert response.status_code == 200
    tier = response.json()["ticket_tiers"][0]

    assert tier["available_quantity"] == 60
    assert tier["is_available"] is True


def test_sold_out_tier_is_unavailable(event_factory):
    event_id, _ = event_factory(capacity=100, held=40, sold=60)

    response = client.get(f"/events/{event_id}")

    assert response.status_code == 200
    tier = response.json()["ticket_tiers"][0]

    assert tier["available_quantity"] == 0
    assert tier["is_available"] is False


def test_internal_inventory_fields_are_not_exposed(event_factory):
    event_id, _ = event_factory()

    response = client.get(f"/events/{event_id}")

    assert response.status_code == 200

    event_data = response.json()
    tier = event_data["ticket_tiers"][0]

    assert "capacity" not in tier
    assert "held" not in tier
    assert "sold" not in tier

    assert "status" not in event_data
    assert "created_at" not in event_data


def test_event_pagination_metadata(event_factory):
    for _ in range(3):
        event_factory()

    response = client.get("/events?limit=2&offset=0")

    assert response.status_code == 200
    data = response.json()

    assert data["limit"] == 2
    assert data["offset"] == 0
    assert len(data["items"]) == 2
    assert data["total"] >= 3


@pytest.mark.parametrize(
    "query",
    [
        "?limit=0",
        "?limit=101",
        "?offset=-1",
    ],
)
def test_invalid_pagination_returns_422(query):
    response = client.get(f"/events{query}")

    assert response.status_code == 422


def test_events_are_sorted_by_start_time(event_factory):
    later = datetime.now(timezone.utc) + timedelta(days=20)
    earlier = datetime.now(timezone.utc) + timedelta(days=5)

    event_factory(starts_at=later)
    event_factory(starts_at=earlier)

    response = client.get("/events?limit=100")

    assert response.status_code == 200

    dates = [
        item["starts_at"]
        for item in response.json()["items"]
    ]

    assert dates == sorted(dates)
