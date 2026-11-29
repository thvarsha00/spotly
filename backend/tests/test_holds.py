"""Phase 8A tests: POST /holds against a real PostgreSQL database.

ADAPT THESE TWO PLACES to match your existing auth tests (everything else is generic):
  1. REGISTER_EXTRA  - any extra fields your /auth/register requires (e.g. full name).
  2. login response key "access_token" in _make_user().
Each test creates and deletes only its own rows.
"""
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, text, update

import app.api.holds as holds_module
from app.db import SessionLocal
from app.main import app
from app.models import AuditLog, Event, Hold, TicketType, User

REGISTER_EXTRA: dict = {}  # e.g. {"full_name": "Test User"}
PASSWORD = "Str0ng!Passw0rd#1"


@pytest.fixture()
def world():
    """Tracks everything a test creates and removes only that afterwards."""
    created = {"users": [], "events": [], "tickets": []}
    yield created
    with SessionLocal() as db:
        ticket_ids = created["tickets"]
        user_ids = created["users"]
        hold_ids = [
            str(h) for h in db.execute(select(Hold.id).where(Hold.ticket_type_id.in_(ticket_ids))).scalars()
        ] if ticket_ids else []
        db.execute(delete(AuditLog).where(
            (AuditLog.entity_id.in_(hold_ids)) | (AuditLog.actor_id.in_(user_ids))))
        if ticket_ids:
            db.execute(delete(Hold).where(Hold.ticket_type_id.in_(ticket_ids)))
            db.execute(delete(TicketType).where(TicketType.id.in_(ticket_ids)))
        if created["events"]:
            db.execute(delete(Event).where(Event.id.in_(created["events"])))
        if user_ids:
            db.execute(delete(User).where(User.id.in_(user_ids)))
        db.commit()


def _make_user(world: dict, role: str = "customer") -> dict:
    """Register + login through the real API, then set the role directly in the DB."""
    email = f"holds_{uuid.uuid4().hex[:10]}@example.com"
    c = TestClient(app)
    r = c.post("/auth/register", json={"email": email, "password": PASSWORD, **REGISTER_EXTRA})
    assert r.status_code == 201, r.text
    r = c.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    me = c.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).json()
    user_id = uuid.UUID(me["id"])
    world["users"].append(user_id)
    if role != "customer":
        with SessionLocal() as db:
            db.execute(update(User).where(User.id == user_id).values(role=role))
            db.commit()
    return {"id": user_id, "headers": {"Authorization": f"Bearer {token}"}}


def _make_ticket(world: dict, organizer_id, capacity=20, held=0, sold=0, event_status="published") -> uuid.UUID:
    with SessionLocal() as db:
        ev = Event(
            organizer_id=organizer_id,
            title=f"Holds test {uuid.uuid4().hex[:6]}",
            city="Hyderabad",
            venue="Test Arena",
            starts_at=datetime.now().astimezone() + timedelta(days=30),
            description="test",
            status=event_status,
        )
        db.add(ev)
        db.flush()
        tt = TicketType(event_id=ev.id, name="GA", price_paise=1000, capacity=capacity, held=held, sold=sold)
        db.add(tt)
        db.commit()
        world["events"].append(ev.id)
        world["tickets"].append(tt.id)
        return tt.id


def _counters(ticket_id) -> tuple[int, int, int]:
    with SessionLocal() as db:
        tt = db.get(TicketType, ticket_id)
        return tt.held, tt.sold, tt.capacity


@pytest.fixture()
def setup(world):
    org = _make_user(world, "organizer")
    cust = _make_user(world, "customer")
    return world, org, cust


def _post(headers, ticket_id, qty, **extra):
    return TestClient(app).post(
        "/holds", json={"ticket_type_id": str(ticket_id), "qty": qty, **extra}, headers=headers
    )


# 1, 3
def test_create_hold_success_and_counter(setup):
    world, org, cust = setup
    tid = _make_ticket(world, org["id"])
    r = _post(cust["headers"], tid, 2)
    assert r.status_code == 201, r.text
    body = r.json()
    assert set(body) == {"id", "ticket_type_id", "qty", "status", "expires_at", "created_at"}
    assert body["status"] == "active" and body["qty"] == 2 and body["ticket_type_id"] == str(tid)
    assert _counters(tid)[0] == 2


# 2
def test_expiry_is_five_minutes_of_database_time(setup):
    world, org, cust = setup
    tid = _make_ticket(world, org["id"])
    r = _post(cust["headers"], tid, 1)
    assert r.status_code == 201
    expires = datetime.fromisoformat(r.json()["expires_at"].replace("Z", "+00:00"))
    assert expires.tzinfo is not None
    with SessionLocal() as db:
        hold = db.get(Hold, uuid.UUID(r.json()["id"]))
        # created_at and expires_at both use now() of the same transaction.
        assert hold.expires_at - hold.created_at == timedelta(minutes=5)
        db_now = db.execute(text("select now()")).scalar_one()
        assert timedelta(minutes=4) < hold.expires_at - db_now <= timedelta(minutes=5)


# 4, 5
def test_insufficient_inventory_409_and_unchanged(setup):
    world, org, cust = setup
    tid = _make_ticket(world, org["id"], capacity=5, held=2, sold=1)
    r = _post(cust["headers"], tid, 3)  # only 2 free
    assert r.status_code == 409
    assert _counters(tid) == (2, 1, 5)
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Hold).where(Hold.ticket_type_id == tid)) == 0


# 6
def test_draft_event_404(setup):
    world, org, cust = setup
    tid = _make_ticket(world, org["id"], event_status="draft")
    r = _post(cust["headers"], tid, 1)
    assert r.status_code == 404
    assert _counters(tid)[0] == 0


# 7
def test_missing_ticket_type_404(setup):
    _, _, cust = setup
    assert _post(cust["headers"], uuid.uuid4(), 1).status_code == 404


# 8
def test_unauthenticated_401(setup):
    world, org, _ = setup
    tid = _make_ticket(world, org["id"])
    assert _post({}, tid, 1).status_code == 401


# 9, 10
@pytest.mark.parametrize("role", ["organizer", "admin"])
def test_non_customer_roles_403(world, role):
    org = _make_user(world, "organizer")
    user = _make_user(world, role)
    tid = _make_ticket(world, org["id"])
    assert _post(user["headers"], tid, 1).status_code == 403
    assert _counters(tid)[0] == 0


# 11-15
@pytest.mark.parametrize("qty", [0, 11, -1, True, 2.0, 2.5, "2"])
def test_invalid_qty_rejected(setup, qty):
    world, org, cust = setup
    tid = _make_ticket(world, org["id"])
    assert _post(cust["headers"], tid, qty).status_code == 422
    assert _counters(tid)[0] == 0


@pytest.mark.parametrize("extra", [{"user_id": str(uuid.uuid4())}, {"status": "confirmed"}, {"expires_at": "2099-01-01T00:00:00Z"}])
def test_unexpected_fields_rejected(setup, extra):
    world, org, cust = setup
    tid = _make_ticket(world, org["id"])
    assert _post(cust["headers"], tid, 1, **extra).status_code == 422
    assert _counters(tid)[0] == 0


# 16
def test_audit_log_inserted_once(setup):
    world, org, cust = setup
    tid = _make_ticket(world, org["id"])
    r = _post(cust["headers"], tid, 3)
    assert r.status_code == 201
    hid = r.json()["id"]
    with SessionLocal() as db:
        logs = db.execute(select(AuditLog).where(AuditLog.entity_id == hid)).scalars().all()
        assert len(logs) == 1
        log = logs[0]
        assert log.action == "hold.created" and log.entity == "hold"
        assert log.actor_id == cust["id"]
        assert log.detail["ticket_type_id"] == str(tid) and log.detail["qty"] == 3
        assert "expires_at" in log.detail


# 17
def test_hold_insert_failure_rolls_back_inventory(setup, monkeypatch):
    world, org, cust = setup
    tid = _make_ticket(world, org["id"])

    def boom(*a, **k):
        raise RuntimeError("simulated hold insert failure")

    monkeypatch.setattr(holds_module, "Hold", boom)
    r = TestClient(app, raise_server_exceptions=False).post(
        "/holds", json={"ticket_type_id": str(tid), "qty": 4}, headers=cust["headers"]
    )
    assert r.status_code == 500
    assert _counters(tid)[0] == 0


def test_audit_failure_rolls_back_inventory_and_hold(setup, monkeypatch):
    world, org, cust = setup
    tid = _make_ticket(world, org["id"])

    def boom(*a, **k):
        raise RuntimeError("simulated audit failure")

    monkeypatch.setattr(holds_module, "AuditLog", boom)
    r = TestClient(app, raise_server_exceptions=False).post(
        "/holds", json={"ticket_type_id": str(tid), "qty": 4}, headers=cust["headers"]
    )
    assert r.status_code == 500
    assert _counters(tid)[0] == 0
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Hold).where(Hold.ticket_type_id == tid)) == 0


# 18
def test_concurrent_holds_never_oversell(world):
    org = _make_user(world, "organizer")
    customers = [_make_user(world, "customer") for _ in range(6)]
    tid = _make_ticket(world, org["id"], capacity=20)

    n = 30
    qtys = [(i % 3) + 1 for i in range(n)]  # total demand 60 > capacity 20
    barrier = threading.Barrier(n)

    def attempt(i: int):
        barrier.wait(timeout=30)
        r = _post(customers[i % len(customers)]["headers"], tid, qtys[i])
        return r.status_code, qtys[i]

    with ThreadPoolExecutor(max_workers=n) as pool:
        results = list(pool.map(attempt, range(n)))

    codes = {c for c, _ in results}
    assert codes <= {201, 409}, results
    ok_qty = sum(q for c, q in results if c == 201)
    ok_count = sum(1 for c, _ in results if c == 201)
    assert 0 < ok_qty <= 20
    assert any(c == 409 for c, _ in results)

    held, sold, capacity = _counters(tid)
    assert held + sold <= capacity
    assert held == ok_qty
    with SessionLocal() as db:
        holds = db.execute(select(Hold).where(Hold.ticket_type_id == tid)).scalars().all()
        assert len(holds) == ok_count
        assert sum(h.qty for h in holds if h.status == "active") == held
        audits = db.scalar(
            select(func.count()).select_from(AuditLog).where(AuditLog.entity_id.in_([str(h.id) for h in holds]))
        )
        assert audits == ok_count
