import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, or_, select

from app.core.security import create_access_token, hash_password
from app.db import SessionLocal
from app.main import app
from app.models.audit import AuditLog
from app.models.organizer_application import OrganizerApplication
from app.models.user import User


client = TestClient(app)

TEST_RUN_ID = uuid.uuid4().hex[:12]
TEST_EMAIL_PREFIX = f"spotlyorgtest{TEST_RUN_ID}"


def make_test_email(label):
    return (
        f"{TEST_EMAIL_PREFIX}_{label}_"
        f"{uuid.uuid4().hex[:8]}@example.com"
    )


def create_test_user(role, label):
    email = make_test_email(label)

    with SessionLocal() as db:
        user = User(
            email=email,
            password_hash=hash_password("TestPassword123!"),
            role=role,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        return user.id, email


def auth_headers(user_id):
    token = create_access_token(user_id)
    return {"Authorization": f"Bearer {token}"}


def application_payload():
    return {
        "organization_name": "Spotly Events Collective",
        "about": (
            "We organize professional technology, music, and community "
            "events with a focus on safe and accessible experiences."
        ),
        "website": "https://example.com",
    }


@pytest.fixture(autouse=True)
def cleanup_test_records():
    yield

    with SessionLocal() as db:
        user_ids = list(
            db.scalars(
                select(User.id).where(
                    User.email.like(f"{TEST_EMAIL_PREFIX}%")
                )
            ).all()
        )

        application_ids = [
            str(application_id)
            for application_id in db.scalars(
                select(OrganizerApplication.id).where(
                    OrganizerApplication.user_id.in_(user_ids)
                )
            ).all()
        ]

        if user_ids:
            db.execute(
                delete(AuditLog).where(
                    or_(
                        AuditLog.actor_id.in_(user_ids),
                        (
                            (AuditLog.entity == "organizer_application")
                            & AuditLog.entity_id.in_(application_ids)
                        ),
                    )
                )
            )

            db.execute(
                delete(OrganizerApplication).where(
                    OrganizerApplication.user_id.in_(user_ids)
                )
            )

            db.execute(
                delete(User).where(User.id.in_(user_ids))
            )

        db.commit()


def submit_application(user_id, payload=None):
    return client.post(
        "/organizer-applications",
        headers=auth_headers(user_id),
        json=payload if payload is not None else application_payload(),
    )


def test_unauthenticated_user_cannot_submit_application():
    response = client.post(
        "/organizer-applications",
        json=application_payload(),
    )

    assert response.status_code == 401


def test_customer_can_submit_organizer_application():
    user_id, _ = create_test_user("customer", "submit")

    response = submit_application(user_id)

    assert response.status_code == 201

    data = response.json()

    assert data["user_id"] == str(user_id)
    assert data["organization_name"] == "Spotly Events Collective"
    assert data["status"] == "pending"
    assert data["website"] == "https://example.com"
    assert data["reviewed_by"] is None
    assert data["reviewed_at"] is None

    with SessionLocal() as db:
        user = db.get(User, user_id)

        assert user is not None
        assert user.role == "customer"

        application = db.get(
            OrganizerApplication,
            uuid.UUID(data["id"]),
        )

        assert application is not None

        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.entity == "organizer_application",
                AuditLog.entity_id == data["id"],
                AuditLog.action == "organizer_application.submitted",
            )
        )

        assert audit is not None

    me_response = client.get(
        "/organizer-applications/me",
        headers=auth_headers(user_id),
    )

    assert me_response.status_code == 200
    assert me_response.json()["id"] == data["id"]


def test_customer_cannot_submit_duplicate_active_application():
    user_id, _ = create_test_user("customer", "duplicate")

    first = submit_application(user_id)
    second = submit_application(user_id)

    assert first.status_code == 201
    assert second.status_code == 409

    with SessionLocal() as db:
        applications = db.scalars(
            select(OrganizerApplication).where(
                OrganizerApplication.user_id == user_id
            )
        ).all()

        assert len(applications) == 1


def test_organizer_cannot_submit_customer_application():
    user_id, _ = create_test_user("organizer", "existing_organizer")

    response = submit_application(user_id)

    assert response.status_code == 403


def test_admin_cannot_submit_customer_application():
    user_id, _ = create_test_user("admin", "existing_admin")

    response = submit_application(user_id)

    assert response.status_code == 403


def test_customer_without_application_gets_404_from_me_endpoint():
    user_id, _ = create_test_user("customer", "no_application")

    response = client.get(
        "/organizer-applications/me",
        headers=auth_headers(user_id),
    )

    assert response.status_code == 404


def test_invalid_application_payload_is_rejected():
    user_id, _ = create_test_user("customer", "invalid_payload")

    response = submit_application(
        user_id,
        {
            "organization_name": "A",
            "about": "Too short",
            "website": "not-a-valid-website",
        },
    )

    assert response.status_code == 422


def test_customer_cannot_list_organizer_applications():
    user_id, _ = create_test_user("customer", "list_forbidden")

    response = client.get(
        "/admin/organizer-applications",
        headers=auth_headers(user_id),
    )

    assert response.status_code == 403


def test_admin_can_list_pending_applications():
    applicant_id, applicant_email = create_test_user(
        "customer", "list_applicant"
    )
    admin_id, _ = create_test_user("admin", "list_admin")

    submission = submit_application(applicant_id)

    assert submission.status_code == 201

    response = client.get(
        "/admin/organizer-applications",
        headers=auth_headers(admin_id),
    )

    assert response.status_code == 200

    matching = [
        item
        for item in response.json()
        if item["id"] == submission.json()["id"]
    ]

    assert len(matching) == 1
    assert matching[0]["applicant_email"] == applicant_email
    assert matching[0]["status"] == "pending"


def test_admin_can_filter_all_application_statuses():
    admin_id, _ = create_test_user("admin", "filter_admin")

    response = client.get(
        "/admin/organizer-applications?status=all",
        headers=auth_headers(admin_id),
    )

    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_invalid_admin_application_filter_is_rejected():
    admin_id, _ = create_test_user("admin", "invalid_filter")

    response = client.get(
        "/admin/organizer-applications?status=unknown",
        headers=auth_headers(admin_id),
    )

    assert response.status_code == 422


def test_admin_approval_promotes_customer_to_organizer():
    applicant_id, applicant_email = create_test_user(
        "customer", "approval_applicant"
    )
    admin_id, _ = create_test_user("admin", "approval_admin")

    submission = submit_application(applicant_id)

    assert submission.status_code == 201

    application_id = submission.json()["id"]

    response = client.patch(
        f"/admin/organizer-applications/{application_id}",
        headers=auth_headers(admin_id),
        json={
            "decision": "approved",
            "review_note": "Application verified and approved.",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "approved"
    assert data["applicant_email"] == applicant_email
    assert data["reviewed_by"] == str(admin_id)
    assert data["review_note"] == "Application verified and approved."
    assert data["reviewed_at"] is not None

    with SessionLocal() as db:
        applicant = db.get(User, applicant_id)

        assert applicant is not None
        assert applicant.role == "organizer"

        application = db.get(
            OrganizerApplication,
            uuid.UUID(application_id),
        )

        assert application is not None
        assert application.status == "approved"

        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.entity == "organizer_application",
                AuditLog.entity_id == application_id,
                AuditLog.action == "organizer_application.approved",
            )
        )

        assert audit is not None

    me_response = client.get(
        "/auth/me",
        headers=auth_headers(applicant_id),
    )

    assert me_response.status_code == 200
    assert me_response.json()["role"] == "organizer"


def test_admin_rejection_keeps_customer_role():
    applicant_id, _ = create_test_user(
        "customer", "rejection_applicant"
    )
    admin_id, _ = create_test_user("admin", "rejection_admin")

    submission = submit_application(applicant_id)

    assert submission.status_code == 201

    application_id = submission.json()["id"]

    response = client.patch(
        f"/admin/organizer-applications/{application_id}",
        headers=auth_headers(admin_id),
        json={
            "decision": "rejected",
            "review_note": "Please provide more organization details.",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "rejected"

    with SessionLocal() as db:
        applicant = db.get(User, applicant_id)

        assert applicant is not None
        assert applicant.role == "customer"

        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.entity == "organizer_application",
                AuditLog.entity_id == application_id,
                AuditLog.action == "organizer_application.rejected",
            )
        )

        assert audit is not None


def test_customer_can_resubmit_after_previous_application_was_rejected():
    applicant_id, _ = create_test_user(
        "customer", "resubmit_applicant"
    )
    admin_id, _ = create_test_user("admin", "resubmit_admin")

    first_submission = submit_application(applicant_id)

    assert first_submission.status_code == 201

    first_id = first_submission.json()["id"]

    rejection = client.patch(
        f"/admin/organizer-applications/{first_id}",
        headers=auth_headers(admin_id),
        json={
            "decision": "rejected",
            "review_note": "Needs further information.",
        },
    )

    assert rejection.status_code == 200

    second_submission = submit_application(
        applicant_id,
        {
            "organization_name": "Updated Events Organization",
            "about": (
                "We have updated our organization details and now "
                "provide more information about our event operations."
            ),
            "website": None,
        },
    )

    assert second_submission.status_code == 201
    assert second_submission.json()["status"] == "pending"
    assert second_submission.json()["id"] != first_id


def test_customer_cannot_review_organizer_application():
    applicant_id, _ = create_test_user(
        "customer", "review_applicant"
    )
    reviewer_id, _ = create_test_user(
        "customer", "review_customer"
    )

    submission = submit_application(applicant_id)

    assert submission.status_code == 201

    response = client.patch(
        f"/admin/organizer-applications/{submission.json()['id']}",
        headers=auth_headers(reviewer_id),
        json={"decision": "approved"},
    )

    assert response.status_code == 403


def test_repeated_application_review_returns_409():
    applicant_id, _ = create_test_user(
        "customer", "repeat_applicant"
    )
    admin_id, _ = create_test_user("admin", "repeat_admin")

    submission = submit_application(applicant_id)

    assert submission.status_code == 201

    application_id = submission.json()["id"]

    first_review = client.patch(
        f"/admin/organizer-applications/{application_id}",
        headers=auth_headers(admin_id),
        json={"decision": "rejected"},
    )

    assert first_review.status_code == 200

    second_review = client.patch(
        f"/admin/organizer-applications/{application_id}",
        headers=auth_headers(admin_id),
        json={"decision": "approved"},
    )

    assert second_review.status_code == 409

    with SessionLocal() as db:
        applicant = db.get(User, applicant_id)

        assert applicant is not None
        assert applicant.role == "customer"


def test_review_of_nonexistent_application_returns_404():
    admin_id, _ = create_test_user("admin", "missing_admin")

    response = client.patch(
        f"/admin/organizer-applications/{uuid.uuid4()}",
        headers=auth_headers(admin_id),
        json={"decision": "approved"},
    )

    assert response.status_code == 404


def test_invalid_review_decision_is_rejected():
    admin_id, _ = create_test_user("admin", "invalid_decision_admin")

    response = client.patch(
        f"/admin/organizer-applications/{uuid.uuid4()}",
        headers=auth_headers(admin_id),
        json={"decision": "promoted"},
    )

    assert response.status_code == 422
