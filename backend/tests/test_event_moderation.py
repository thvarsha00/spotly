import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.security import create_access_token, hash_password
from app.db import SessionLocal
from app.main import app
from app.models.audit import AuditLog
from app.models.event import Event
from app.models.ticket_type import TicketType
from app.models.user import User


client = TestClient(app)

TEST_RUN_ID = uuid.uuid4().hex[:12]
TEST_EMAIL_PREFIX = f"spotlymoderation{TEST_RUN_ID}"


@pytest.fixture
def user_factory():
    """Create isolated users and remove their test records afterwards."""

    user_ids = []

    def create_user(role="customer"):
        user_id = uuid.uuid4()
        email = (
            f"{TEST_EMAIL_PREFIX}_{uuid.uuid4().hex[:8]}@example.com"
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
            event_ids = db.scalars(
                select(Event.id).where(
                    Event.organizer_id.in_(user_ids)
                )
            ).all()

            event_id_strings = [str(event_id) for event_id in event_ids]

            db.execute(
                delete(AuditLog).where(
                    (AuditLog.actor_id.in_(user_ids))
                    | (AuditLog.entity_id.in_(event_id_strings))
                )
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
    token = create_access_token(str(user_id))
    return {"Authorization": f"Bearer {token}"}


def valid_event_payload():
    return {
        "title": "Moderation Test Festival",
        "city": "Hyderabad",
        "venue": "Test Convention Centre",
        "starts_at": (
            datetime.now(timezone.utc) + timedelta(days=30)
        ).isoformat(),
        "description": "An event created for moderation workflow tests.",
        "ticket_tier": {
            "name": "General Admission",
            "price_paise": 49900,
            "capacity": 120,
        },
    }


def create_event(organizer_id):
    response = client.post(
        "/events",
        json=valid_event_payload(),
        headers=auth_headers(organizer_id),
    )
    assert response.status_code == 201, response.text
    return response.json()


def submit_event(organizer_id, event_id):
    return client.post(
        f"/events/{event_id}/submit",
        headers=auth_headers(organizer_id),
    )


def test_organizer_can_view_only_their_own_events(user_factory):
    organizer_id = user_factory(role="organizer")
    other_organizer_id = user_factory(role="organizer")

    own_event = create_event(organizer_id)
    other_event = create_event(other_organizer_id)

    response = client.get(
        "/events/mine",
        headers=auth_headers(organizer_id),
    )

    assert response.status_code == 200
    data = response.json()

    returned_ids = [item["id"] for item in data["items"]]
    assert own_event["id"] in returned_ids
    assert other_event["id"] not in returned_ids


def test_organizer_can_submit_draft_event_for_review(user_factory):
    organizer_id = user_factory(role="organizer")
    event = create_event(organizer_id)

    response = submit_event(organizer_id, event["id"])

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "pending_review"
    assert response.json()["submitted_at"] is not None

    with SessionLocal() as db:
        saved_event = db.get(Event, uuid.UUID(event["id"]))
        assert saved_event.status == "pending_review"
        assert saved_event.submitted_at is not None


def test_non_owner_cannot_submit_another_organizers_event(user_factory):
    organizer_id = user_factory(role="organizer")
    other_organizer_id = user_factory(role="organizer")
    event = create_event(organizer_id)

    response = submit_event(other_organizer_id, event["id"])

    assert response.status_code == 404


def test_customer_cannot_submit_event(user_factory):
    organizer_id = user_factory(role="organizer")
    customer_id = user_factory(role="customer")
    event = create_event(organizer_id)

    response = client.post(
        f"/events/{event['id']}/submit",
        headers=auth_headers(customer_id),
    )

    assert response.status_code == 403


def test_submitted_event_is_hidden_from_public_until_approved(user_factory):
    organizer_id = user_factory(role="organizer")
    event = create_event(organizer_id)

    submit_response = submit_event(organizer_id, event["id"])
    assert submit_response.status_code == 200

    detail_response = client.get(f"/events/{event['id']}")
    assert detail_response.status_code == 404

    list_response = client.get("/events")
    assert list_response.status_code == 200

    public_ids = [
        item["id"] for item in list_response.json()["items"]
    ]
    assert event["id"] not in public_ids


def test_admin_can_view_pending_event_submissions(user_factory):
    organizer_id = user_factory(role="organizer")
    admin_id = user_factory(role="admin")
    event = create_event(organizer_id)

    submit_response = submit_event(organizer_id, event["id"])
    assert submit_response.status_code == 200

    response = client.get(
        "/admin/events",
        headers=auth_headers(admin_id),
    )

    assert response.status_code == 200, response.text
    data = response.json()

    matching_events = [
        item for item in data["items"]
        if item["id"] == event["id"]
    ]

    assert len(matching_events) == 1
    assert matching_events[0]["status"] == "pending_review"
    assert matching_events[0]["organizer_email"].startswith(
        TEST_EMAIL_PREFIX
    )


def test_admin_can_approve_event_and_publish_it(user_factory):
    organizer_id = user_factory(role="organizer")
    admin_id = user_factory(role="admin")
    event = create_event(organizer_id)

    submit_response = submit_event(organizer_id, event["id"])
    assert submit_response.status_code == 200

    review_response = client.patch(
        f"/admin/events/{event['id']}/review",
        json={
            "decision": "approved",
            "review_note": "Event details verified.",
        },
        headers=auth_headers(admin_id),
    )

    assert review_response.status_code == 200, review_response.text
    reviewed_event = review_response.json()

    assert reviewed_event["status"] == "published"
    assert reviewed_event["review_note"] == "Event details verified."
    assert reviewed_event["reviewed_at"] is not None

    public_response = client.get(f"/events/{event['id']}")
    assert public_response.status_code == 200
    assert public_response.json()["id"] == event["id"]

    with SessionLocal() as db:
        saved_event = db.get(Event, uuid.UUID(event["id"]))
        assert saved_event.status == "published"
        assert saved_event.reviewed_by == admin_id


def test_admin_can_reject_event_and_keep_it_hidden(user_factory):
    organizer_id = user_factory(role="organizer")
    admin_id = user_factory(role="admin")
    event = create_event(organizer_id)

    submit_response = submit_event(organizer_id, event["id"])
    assert submit_response.status_code == 200

    review_response = client.patch(
        f"/admin/events/{event['id']}/review",
        json={
            "decision": "rejected",
            "review_note": "Please provide a clearer event description.",
        },
        headers=auth_headers(admin_id),
    )

    assert review_response.status_code == 200, review_response.text
    reviewed_event = review_response.json()

    assert reviewed_event["status"] == "rejected"
    assert reviewed_event["review_note"] == (
        "Please provide a clearer event description."
    )

    public_response = client.get(f"/events/{event['id']}")
    assert public_response.status_code == 404


def test_organizer_can_resubmit_rejected_event(user_factory):
    organizer_id = user_factory(role="organizer")
    admin_id = user_factory(role="admin")
    event = create_event(organizer_id)

    assert submit_event(organizer_id, event["id"]).status_code == 200

    rejection = client.patch(
        f"/admin/events/{event['id']}/review",
        json={
            "decision": "rejected",
            "review_note": "Please update the description.",
        },
        headers=auth_headers(admin_id),
    )
    assert rejection.status_code == 200
    assert rejection.json()["status"] == "rejected"

    resubmission = submit_event(organizer_id, event["id"])

    assert resubmission.status_code == 200, resubmission.text
    assert resubmission.json()["status"] == "pending_review"
    assert resubmission.json()["review_note"] is None
    assert resubmission.json()["reviewed_at"] is None


def test_event_cannot_be_submitted_twice_while_pending(user_factory):
    organizer_id = user_factory(role="organizer")
    event = create_event(organizer_id)

    first_response = submit_event(organizer_id, event["id"])
    assert first_response.status_code == 200

    second_response = submit_event(organizer_id, event["id"])
    assert second_response.status_code == 409


def test_admin_cannot_review_event_that_is_not_pending(user_factory):
    organizer_id = user_factory(role="organizer")
    admin_id = user_factory(role="admin")
    event = create_event(organizer_id)

    response = client.patch(
        f"/admin/events/{event['id']}/review",
        json={"decision": "approved"},
        headers=auth_headers(admin_id),
    )

    assert response.status_code == 409


def test_organizer_cannot_review_event(user_factory):
    organizer_id = user_factory(role="organizer")
    event = create_event(organizer_id)
    assert submit_event(organizer_id, event["id"]).status_code == 200

    response = client.patch(
        f"/admin/events/{event['id']}/review",
        json={"decision": "approved"},
        headers=auth_headers(organizer_id),
    )

    assert response.status_code == 403


def test_review_request_rejects_invalid_decision(user_factory):
    organizer_id = user_factory(role="organizer")
    admin_id = user_factory(role="admin")
    event = create_event(organizer_id)
    assert submit_event(organizer_id, event["id"]).status_code == 200

    response = client.patch(
        f"/admin/events/{event['id']}/review",
        json={"decision": "maybe"},
        headers=auth_headers(admin_id),
    )

    assert response.status_code == 422


def test_submission_and_review_create_audit_logs(user_factory):
    organizer_id = user_factory(role="organizer")
    admin_id = user_factory(role="admin")
    event = create_event(organizer_id)

    submission = submit_event(organizer_id, event["id"])
    assert submission.status_code == 200

    review = client.patch(
        f"/admin/events/{event['id']}/review",
        json={
            "decision": "approved",
            "review_note": "Approved for publication.",
        },
        headers=auth_headers(admin_id),
    )
    assert review.status_code == 200

    with SessionLocal() as db:
        logs = db.scalars(
            select(AuditLog).where(
                AuditLog.entity == "event",
                AuditLog.entity_id == event["id"],
            )
        ).all()

        actions = {log.action for log in logs}

        assert "event.submitted" in actions
        assert "event.approved" in actions

