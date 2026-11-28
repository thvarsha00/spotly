
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.security import create_access_token, hash_password
from app.db import SessionLocal
from app.main import app
from app.models.audit import AuditLog
from app.models.user import User

client = TestClient(app)

TEST_RUN_ID = uuid.uuid4().hex[:12]
TEST_EMAIL_PREFIX = f"spotlyadmintest{TEST_RUN_ID}"


def make_test_email(label: str) -> str:
    return f"{TEST_EMAIL_PREFIX}_{label}_{uuid.uuid4().hex[:8]}@example.com"


@pytest.fixture(autouse=True)
def cleanup_test_records():
    yield
    with SessionLocal() as db:
        db.execute(
            delete(AuditLog).where(
                AuditLog.detail["email"].astext.like(f"{TEST_EMAIL_PREFIX}%")
            )
        )
        db.execute(
            delete(User).where(User.email.like(f"{TEST_EMAIL_PREFIX}%"))
        )
        db.commit()


def create_test_user(email: str, role: str) -> User:
    with SessionLocal() as db:
        user = User(
            email=email,
            password_hash=hash_password("TestPassword123!"),
            role=role,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user


def auth_headers(user: User) -> dict:
    token = create_access_token(user.id)
    return {"Authorization": f"Bearer {token}"}


def test_admin_can_promote_customer_to_organizer():
    admin = create_test_user(make_test_email("admin"), "admin")
    customer = create_test_user(make_test_email("customer"), "customer")

    response = client.post(
        f"/admin/organizers/{customer.id}",
        headers=auth_headers(admin),
    )

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == str(customer.id)
    assert data["role"] == "organizer"


def test_promotion_creates_audit_log():
    admin = create_test_user(make_test_email("auditadmin"), "admin")
    customer_email = make_test_email("auditcustomer")
    customer = create_test_user(customer_email, "customer")

    response = client.post(
        f"/admin/organizers/{customer.id}",
        headers=auth_headers(admin),
    )

    assert response.status_code == 200

    with SessionLocal() as db:
        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.actor_id == admin.id,
                AuditLog.action == "user.promoted_to_organizer",
                AuditLog.entity_id == str(customer.id),
            )
        )

        assert audit is not None
        assert audit.detail["email"] == customer_email
        assert audit.detail["previous_role"] == "customer"
        assert audit.detail["new_role"] == "organizer"


def test_customer_cannot_promote_users():
    customer = create_test_user(make_test_email("customer"), "customer")
    target = create_test_user(make_test_email("target"), "customer")

    response = client.post(
        f"/admin/organizers/{target.id}",
        headers=auth_headers(customer),
    )

    assert response.status_code == 403


def test_organizer_cannot_promote_users():
    organizer = create_test_user(make_test_email("organizer"), "organizer")
    target = create_test_user(make_test_email("target"), "customer")

    response = client.post(
        f"/admin/organizers/{target.id}",
        headers=auth_headers(organizer),
    )

    assert response.status_code == 403


def test_promoting_nonexistent_user_returns_404():
    admin = create_test_user(make_test_email("admin"), "admin")
    missing_user_id = uuid.uuid4()

    response = client.post(
        f"/admin/organizers/{missing_user_id}",
        headers=auth_headers(admin),
    )

    assert response.status_code == 404


def test_promoting_existing_organizer_returns_409():
    admin = create_test_user(make_test_email("admin"), "admin")
    organizer = create_test_user(make_test_email("organizer"), "organizer")

    response = client.post(
        f"/admin/organizers/{organizer.id}",
        headers=auth_headers(admin),
    )

    assert response.status_code == 409
