import concurrent.futures
import uuid
from datetime import timedelta
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, delete

from app.core import security as core_security
from app.core.security import create_access_token, hash_password, verify_password
from app.db import SessionLocal
from app.main import app
from app.models.user import User

client = TestClient(app)

# Dedicated unique alphanumeric test-run prefix to ensure test isolation without SQL wildcard collisions
TEST_RUN_ID = uuid.uuid4().hex[:12]
TEST_EMAIL_PREFIX = f"spotlytestrun{TEST_RUN_ID}"


def make_test_email(label: str = "user") -> str:
    """Generate a unique test email scoped strictly to the current test run."""
    return f"{TEST_EMAIL_PREFIX}_{label}_{uuid.uuid4().hex[:8]}@example.com"


@pytest.fixture(autouse=True)
def cleanup_test_users():
    """Clean up only test user records created during this test run."""
    yield
    with SessionLocal() as db:
        # Delete only records matching this run's unique prefix; never touch seeded or dev users
        db.execute(delete(User).where(User.email.like(f"{TEST_EMAIL_PREFIX}%")))
        db.commit()


def test_successful_customer_registration():
    """1. Test successful customer registration."""
    email = make_test_email("reg")
    response = client.post(
        "/auth/register",
        json={"email": email, "password": "SecretPassword123!"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == email
    assert data["role"] == "customer"
    assert "id" in data
    assert "password" not in data
    assert "password_hash" not in data


def test_password_is_hashed_not_plaintext():
    """2. Test password is securely hashed with bcrypt in the database, not stored as plaintext."""
    email = make_test_email("hash")
    raw_password = "MySecurePassword123!"
    client.post(
        "/auth/register",
        json={"email": email, "password": raw_password},
    )

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        assert user.password_hash != raw_password
        assert user.password_hash.startswith("$2b$") or user.password_hash.startswith("$2a$")
        assert verify_password(raw_password, user.password_hash) is True


def test_duplicate_registration_returns_409():
    """3. Test duplicate registration returns HTTP 409 Conflict."""
    email = make_test_email("dup")
    client.post(
        "/auth/register",
        json={"email": email, "password": "SecretPassword123!"},
    )
    # Attempt second registration with same email
    response2 = client.post(
        "/auth/register",
        json={"email": email, "password": "AnotherPassword456!"},
    )
    assert response2.status_code == 409
    assert "already exists" in response2.json()["detail"]


def test_registration_with_admin_role_rejected():
    """4. Test registration rejects extra fields including attempts to specify role: admin."""
    email = make_test_email("admin_exploit")
    response = client.post(
        "/auth/register",
        json={"email": email, "password": "SecretPassword123!", "role": "admin"},
    )
    # Extra field forbidden by Pydantic ConfigDict(extra="forbid")
    assert response.status_code == 422


def test_successful_login():
    """5. Test successful login returns a valid JWT access token."""
    email = make_test_email("login")
    password = "ValidPassword123!"
    client.post(
        "/auth/register",
        json={"email": email, "password": password},
    )

    response = client.post(
        "/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["expires_in"] == 1800  # 30 mins in seconds


def test_incorrect_password_rejected():
    """6. Test incorrect password returns generic 401 Unauthorized."""
    email = make_test_email("badpw")
    client.post(
        "/auth/register",
        json={"email": email, "password": "CorrectPassword123!"},
    )

    response = client.post(
        "/auth/login",
        json={"email": email, "password": "WrongPassword999!"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


def test_unknown_email_produces_identical_generic_error():
    """7. Test unknown email produces the exact same generic authentication error without disclosing existence."""
    email = make_test_email("unknown")
    response = client.post(
        "/auth/login",
        json={"email": email, "password": "AnyPassword123!"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


def test_valid_jwt_authenticates_user():
    """8. Test valid JWT authenticates the user on protected endpoint /auth/me."""
    email = make_test_email("jwt_auth")
    password = "ValidPassword123!"
    reg_resp = client.post(
        "/auth/register",
        json={"email": email, "password": password},
    )
    user_id = reg_resp.json()["id"]

    login_resp = client.post(
        "/auth/login",
        json={"email": email, "password": password},
    )
    token = login_resp.json()["access_token"]

    me_resp = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["id"] == user_id
    assert me_resp.json()["email"] == email


def test_invalid_jwt_rejected():
    """9. Test invalid/corrupted JWT is rejected with HTTP 401."""
    response = client.get(
        "/auth/me",
        headers={"Authorization": "Bearer invalid.token.payload"},
    )
    assert response.status_code == 401
    assert "Invalid authentication token" in response.json()["detail"]


def test_expired_jwt_rejected():
    """10. Test expired JWT token is rejected with HTTP 401."""
    user_id = uuid.uuid4()
    expired_token = create_access_token(user_id, expires_delta=timedelta(seconds=-10))

    response = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert response.status_code == 401
    assert "Token has expired" in response.json()["detail"]


def test_deleted_or_nonexistent_database_user_rejected():
    """11. Test that a token for a deleted or nonexistent database user is rejected."""
    nonexistent_user_id = uuid.uuid4()
    token = create_access_token(nonexistent_user_id)

    response = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 401
    assert "User not found" in response.json()["detail"]


def test_customer_cannot_access_admin_endpoints():
    """12. Test customer role receives HTTP 403 Forbidden when attempting to access admin endpoints."""
    email = make_test_email("cust_forbidden")
    password = "CustomerPassword123!"
    client.post(
        "/auth/register",
        json={"email": email, "password": password},
    )
    login_resp = client.post(
        "/auth/login",
        json={"email": email, "password": password},
    )
    token = login_resp.json()["access_token"]

    admin_resp = client.get(
        "/auth/admin/verify",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert admin_resp.status_code == 403
    assert "Admin privileges required" in admin_resp.json()["detail"]


def test_admin_can_access_admin_endpoints():
    """13. Test admin role is allowed access to admin-only endpoints with a valid bcrypt hash."""
    email = make_test_email("admin")
    password = "AdminPassword123!"
    with SessionLocal() as db:
        admin_user = User(
            email=email,
            password_hash=hash_password(password),
            role="admin",
        )
        db.add(admin_user)
        db.commit()
        db.refresh(admin_user)
        admin_id = admin_user.id

    token = create_access_token(admin_id)

    admin_resp = client.get(
        "/auth/admin/verify",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert admin_resp.status_code == 200
    assert admin_resp.json()["id"] == str(admin_id)
    assert admin_resp.json()["role"] == "admin"


def test_database_role_changes_respected_immediately():
    """14. Test that role changes in PostgreSQL are respected immediately even when using an older token."""
    email = make_test_email("role_change")
    password = "Password123!"
    reg_resp = client.post(
        "/auth/register",
        json={"email": email, "password": password},
    )
    user_id = uuid.UUID(reg_resp.json()["id"])

    # Customer obtains token
    login_resp = client.post(
        "/auth/login",
        json={"email": email, "password": password},
    )
    token = login_resp.json()["access_token"]

    # Customer tries admin route -> 403
    resp1 = client.get("/auth/admin/verify", headers={"Authorization": f"Bearer {token}"})
    assert resp1.status_code == 403

    # Direct database role promotion to admin
    with SessionLocal() as db:
        u = db.get(User, user_id)
        assert u is not None
        u.role = "admin"
        db.commit()

    # Same existing token now accesses admin route -> 200 OK because role is loaded from database
    resp2 = client.get("/auth/admin/verify", headers={"Authorization": f"Bearer {token}"})
    assert resp2.status_code == 200
    assert resp2.json()["role"] == "admin"


# =========================================================================
# Security Review Regression Tests
# =========================================================================

def test_unknown_email_executes_password_verification_against_dummy_hash():
    """15. Test that unknown-email login performs bcrypt verification against the precomputed dummy hash."""
    unknown_email = make_test_email("dummy_verify")
    password_attempt = "RandomPassword123!"

    with patch("app.api.auth.verify_password", wraps=verify_password) as mock_verify:
        response = client.post(
            "/auth/login",
            json={"email": unknown_email, "password": password_attempt},
        )
        assert response.status_code == 401
        assert response.json()["detail"] == "Invalid email or password"

        # Verify verify_password was indeed called with the dummy hash
        mock_verify.assert_called_once_with(password_attempt, core_security.DUMMY_PASSWORD_HASH)


def test_incorrect_password_for_existing_user_returns_identical_401():
    """16. Test that incorrect password returns the exact same HTTP 401 response shape as unknown email."""
    email = make_test_email("existing_same_401")
    client.post(
        "/auth/register",
        json={"email": email, "password": "CorrectPassword123!"},
    )

    bad_pw_resp = client.post(
        "/auth/login",
        json={"email": email, "password": "WrongPassword123!"},
    )
    unknown_resp = client.post(
        "/auth/login",
        json={"email": make_test_email("nonexistent"), "password": "WrongPassword123!"},
    )

    assert bad_pw_resp.status_code == 401
    assert unknown_resp.status_code == 401
    assert bad_pw_resp.json() == unknown_resp.json()
    assert bad_pw_resp.headers.get("www-authenticate") == unknown_resp.headers.get("www-authenticate")


def test_concurrent_registration_attempts_result_in_exactly_one_account():
    """17. Test that concurrent registration requests for the same email result in exactly one account and no HTTP 500."""
    email = make_test_email("concurrent")
    password = "ConcurrentPass123!"

    def do_register():
        # Use a fresh test client per thread
        thread_client = TestClient(app)
        return thread_client.post(
            "/auth/register",
            json={"email": email, "password": password},
        )

    # Fire 5 concurrent registration attempts for the exact same email
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(do_register) for _ in range(5)]
        results = [f.result() for f in futures]

    statuses = [r.status_code for r in results]
    # No server errors allowed
    assert 500 not in statuses
    # Exactly one request must succeed with 201 Created
    assert statuses.count(201) == 1
    # All other concurrent requests must receive 409 Conflict
    assert statuses.count(409) == 4

    # Confirm exactly one user exists in the database
    with SessionLocal() as db:
        users = db.scalars(select(User).where(User.email == email)).all()
        assert len(users) == 1


def test_password_exactly_72_utf8_bytes_accepted():
    """18. Test a password of exactly 72 UTF-8 bytes is accepted."""
    email = make_test_email("72bytes")
    # 72 ASCII characters == exactly 72 bytes
    password_72_bytes = "A" * 72
    assert len(password_72_bytes.encode("utf-8")) == 72

    reg_resp = client.post(
        "/auth/register",
        json={"email": email, "password": password_72_bytes},
    )
    assert reg_resp.status_code == 201

    login_resp = client.post(
        "/auth/login",
        json={"email": email, "password": password_72_bytes},
    )
    assert login_resp.status_code == 200


def test_password_exceeding_72_utf8_bytes_rejected_with_422():
    """19. Test a password exceeding 72 UTF-8 bytes is rejected with HTTP 422."""
    email = make_test_email("73bytes")
    password_73_bytes = "A" * 73
    assert len(password_73_bytes.encode("utf-8")) == 73

    reg_resp = client.post(
        "/auth/register",
        json={"email": email, "password": password_73_bytes},
    )
    assert reg_resp.status_code == 422
    assert "72 UTF-8 bytes" in str(reg_resp.json())

    login_resp = client.post(
        "/auth/login",
        json={"email": email, "password": password_73_bytes},
    )
    assert login_resp.status_code == 422
    assert "72 UTF-8 bytes" in str(login_resp.json())


def test_multibyte_utf8_passwords_validated_by_bytes_not_characters():
    """20. Test multibyte UTF-8 password exceeds 72 bytes even if character count is small (<72)."""
    email = make_test_email("multibyte")
    # The Euro symbol '€' is 3 bytes in UTF-8. 25 '€' characters = 75 bytes (well under 72 chars, but > 72 bytes).
    euro_password_75_bytes = "€" * 25
    assert len(euro_password_75_bytes) == 25  # only 25 characters
    assert len(euro_password_75_bytes.encode("utf-8")) == 75  # 75 UTF-8 bytes

    reg_resp = client.post(
        "/auth/register",
        json={"email": email, "password": euro_password_75_bytes},
    )
    assert reg_resp.status_code == 422
    assert "72 UTF-8 bytes" in str(reg_resp.json())

    # Now test valid multibyte password: 24 '€' = 72 bytes
    euro_password_72_bytes = "€" * 24
    assert len(euro_password_72_bytes) == 24
    assert len(euro_password_72_bytes.encode("utf-8")) == 72

    email_valid = make_test_email("multibyte_ok")
    reg_ok = client.post(
        "/auth/register",
        json={"email": email_valid, "password": euro_password_72_bytes},
    )
    assert reg_ok.status_code == 201


def test_failed_registration_transactions_rolled_back_correctly():
    """21. Test session remains usable and clean after rollback on failed registration."""
    email = make_test_email("rollback")

    # Pre-create user to trigger duplicate conflict
    client.post("/auth/register", json={"email": email, "password": "Password123!"})

    # Trigger duplicate conflict
    resp_conflict = client.post("/auth/register", json={"email": email, "password": "Password123!"})
    assert resp_conflict.status_code == 409

    # Immediately perform successful registration on fresh email to ensure session/connection wasn't poisoned
    new_email = make_test_email("after_rollback")
    resp_ok = client.post("/auth/register", json={"email": new_email, "password": "Password123!"})
    assert resp_ok.status_code == 201


def test_password_with_leading_and_trailing_spaces_preserved():
    """22. Test that passwords with leading/trailing spaces are not stripped, validate by actual length, and work consistently."""
    email = make_test_email("spaces")
    # 8 characters total: 2 leading spaces, 4 characters, 2 trailing spaces
    # Stripped length is 4, which would fail if stripped, but actual character length is 8
    password_with_spaces = "  ab1!  "
    assert len(password_with_spaces) == 8
    assert len(password_with_spaces.strip()) == 4

    # 1. Registration succeeds with actual 8-character password containing spaces
    reg_resp = client.post(
        "/auth/register",
        json={"email": email, "password": password_with_spaces},
    )
    assert reg_resp.status_code == 201
    assert reg_resp.json()["email"] == email

    # 2. Login succeeds with the exact password (including spaces)
    login_resp = client.post(
        "/auth/login",
        json={"email": email, "password": password_with_spaces},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    assert token is not None

    # 3. Login fails when spaces are stripped (confirms password is not trimmed or stripped)
    stripped_login_resp = client.post(
        "/auth/login",
        json={"email": email, "password": password_with_spaces.strip()},
    )
    assert stripped_login_resp.status_code == 401
    assert stripped_login_resp.json()["detail"] == "Invalid email or password"

    # 4. Authenticated request using the token succeeds
    me_resp = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == email


# ---------------------------------------------------------------------------
# JWT sub-claim defensive validation tests (23–25)
# ---------------------------------------------------------------------------

def test_jwt_with_missing_subject_returns_401():
    """23. JWT with missing 'sub' claim returns HTTP 401."""
    import jwt as pyjwt
    from datetime import datetime, timezone, timedelta
    from app.config import settings

    now = datetime.now(timezone.utc)
    token = pyjwt.encode(
        {"iat": now, "exp": now + timedelta(minutes=30)},
        settings.JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )
    resp = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401
    assert "Invalid token payload" in resp.json()["detail"]


def test_jwt_with_non_string_subject_returns_401():
    """24. JWT with a non-string 'sub' claim (integer) returns HTTP 401, not 500.

    PyJWT coerces integer sub claims to strings on encode/decode, so the token
    arrives with sub="12345" (a valid string but invalid UUID). The endpoint
    still returns 401 — either "Invalid token payload" from the UUID branch or
    "Invalid authentication token" from the outer PyJWT/ValueError handler.
    The critical guarantee is: no HTTP 500.
    """
    import jwt as pyjwt
    from datetime import datetime, timezone, timedelta
    from app.config import settings

    now = datetime.now(timezone.utc)
    token = pyjwt.encode(
        {"sub": 12345, "iat": now, "exp": now + timedelta(minutes=30)},
        settings.JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )
    resp = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401
    # PyJWT coerces the integer to a string, so it hits the UUID parse path.
    # Either detail message confirms a clean 401 — not an HTTP 500.
    detail = resp.json()["detail"]
    assert detail in ("Invalid token payload", "Invalid authentication token")


def test_jwt_with_malformed_uuid_subject_returns_401():
    """25. JWT with a string 'sub' that is not a valid UUID returns HTTP 401."""
    import jwt as pyjwt
    from datetime import datetime, timezone, timedelta
    from app.config import settings

    now = datetime.now(timezone.utc)
    token = pyjwt.encode(
        {"sub": "not-a-valid-uuid", "iat": now, "exp": now + timedelta(minutes=30)},
        settings.JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )
    resp = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401
    assert "Invalid token payload" in resp.json()["detail"]

def test_successful_organizer_registration():
    """Organizer registration persists the organizer role and returns it."""
    email = make_test_email("organizer")
    password = "OrganizerPassword123!"

    response = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": password,
            "role": "organizer",
        },
    )

    assert response.status_code == 201
    assert response.json()["email"] == email
    assert response.json()["role"] == "organizer"

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        assert user.role == "organizer"

    login_response = client.post(
        "/auth/login",
        json={"email": email, "password": password},
    )
    assert login_response.status_code == 200

    me_response = client.get(
        "/auth/me",
        headers={
            "Authorization": f"Bearer {login_response.json()['access_token']}"
        },
    )
    assert me_response.status_code == 200
    assert me_response.json()["role"] == "organizer"


def test_registration_rejects_unsupported_role():
    """Registration rejects roles other than customer and organizer."""
    response = client.post(
        "/auth/register",
        json={
            "email": make_test_email("invalid_role"),
            "password": "ValidPassword123!",
            "role": "superuser",
        },
    )

    assert response.status_code == 422
