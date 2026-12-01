"""Phase 8B tests: manual release, automatic expiry, concurrency, rollback (real PostgreSQL)."""
import asyncio
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, text, update

import app.expiry_worker as worker
import app.hold_lifecycle as lifecycle
from app.db import SessionLocal
from app.hold_lifecycle import InventoryInvariantError, expire_due_holds
from app.main import app
from app.models import AuditLog, Event, Hold, TicketType, User

PASSWORD = "Str0ng!Passw0rd#1"


# ---------- helpers (self-contained; only create/delete their own rows) ----------
@pytest.fixture()
def world():
    created = {"users": [], "events": [], "tickets": []}
    yield created
    with SessionLocal() as db:
        tickets, users = created["tickets"], created["users"]
        hold_ids = [str(h) for h in db.execute(
            select(Hold.id).where(Hold.ticket_type_id.in_(tickets))).scalars()] if tickets else []
        db.execute(delete(AuditLog).where(
            (AuditLog.entity_id.in_(hold_ids)) | (AuditLog.actor_id.in_(users))))
        if tickets:
            db.execute(delete(Hold).where(Hold.ticket_type_id.in_(tickets)))
            db.execute(delete(TicketType).where(TicketType.id.in_(tickets)))
        if created["events"]:
            db.execute(delete(Event).where(Event.id.in_(created["events"])))
        if users:
            db.execute(delete(User).where(User.id.in_(users)))
        db.commit()


def _make_user(world, role="customer"):
    email = f"life_{uuid.uuid4().hex[:10]}@example.com"
    c = TestClient(app)
    assert c.post("/auth/register", json={"email": email, "password": PASSWORD}).status_code == 201
    r = c.post("/auth/login", json={"email": email, "password": PASSWORD})
    token = r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    user_id = uuid.UUID(c.get("/auth/me", headers=headers).json()["id"])
    world["users"].append(user_id)
    if role != "customer":
        with SessionLocal() as db:
            db.execute(update(User).where(User.id == user_id).values(role=role))
            db.commit()
    return {"id": user_id, "headers": headers}


def _make_ticket(world, organizer_id, capacity=50):
    with SessionLocal() as db:
        ev = Event(organizer_id=organizer_id, title=f"Life test {uuid.uuid4().hex[:6]}", city="Hyderabad",
                   venue="Test Arena", starts_at=datetime.now().astimezone() + timedelta(days=30),
                   description="test", status="published")
        db.add(ev)
        db.flush()
        tt = TicketType(event_id=ev.id, name="GA", price_paise=1000, capacity=capacity, held=0, sold=0)
        db.add(tt)
        db.commit()
        world["events"].append(ev.id)
        world["tickets"].append(tt.id)
        return tt.id


def _make_hold(ticket_id, user_id, qty=2, status="active", expires_in=timedelta(minutes=-1), fix_counters=True):
    """Insert a hold directly. expires_in is relative to DATABASE time (negative = already due)."""
    with SessionLocal() as db:
        now = db.scalar(select(func.now()))
        hold = Hold(id=uuid.uuid4(), user_id=user_id, ticket_type_id=ticket_id, qty=qty, status=status,
                    expires_at=now + expires_in, closed_at=None if status == "active" else now)
        db.add(hold)
        if fix_counters:  # keep counters consistent with the hold we inserted
            if status == "active":
                db.execute(update(TicketType).where(TicketType.id == ticket_id).values(held=TicketType.held + qty))
            elif status == "confirmed":
                db.execute(update(TicketType).where(TicketType.id == ticket_id).values(sold=TicketType.sold + qty))
        db.commit()
        return hold.id


def _counters(ticket_id):
    with SessionLocal() as db:
        tt = db.get(TicketType, ticket_id)
        return tt.held, tt.sold


def _hold_status(hold_id):
    with SessionLocal() as db:
        return db.get(Hold, hold_id).status


def _audits(hold_id):
    with SessionLocal() as db:
        return db.execute(select(AuditLog).where(AuditLog.entity_id == str(hold_id))).scalars().all()


def _delete(headers, hold_id):
    return TestClient(app).delete(f"/holds/{hold_id}", headers=headers)


@pytest.fixture()
def setup(world):
    org = _make_user(world, "organizer")
    cust = _make_user(world, "customer")
    tid = _make_ticket(world, org["id"])
    return world, org, cust, tid


# ---------- manual release ----------
def test_release_success_restores_inventory_and_audits(setup):
    _, _, cust, tid = setup
    hid = _make_hold(tid, cust["id"], qty=3, expires_in=timedelta(minutes=5))
    assert _counters(tid) == (3, 0)
    r = _delete(cust["headers"], hid)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "released" and body["closed_at"] is not None
    assert "user_id" not in body
    assert _counters(tid) == (0, 0)
    logs = _audits(hid)
    assert len(logs) == 1 and logs[0].action == "hold.released" and logs[0].actor_id == cust["id"]


def test_release_unauthenticated_401(setup):
    _, _, cust, tid = setup
    hid = _make_hold(tid, cust["id"], expires_in=timedelta(minutes=5))
    assert _delete({}, hid).status_code == 401


@pytest.mark.parametrize("role", ["organizer", "admin"])
def test_release_non_customer_403(world, role):
    org = _make_user(world, "organizer")
    other = _make_user(world, role)
    cust = _make_user(world)
    tid = _make_ticket(world, org["id"])
    hid = _make_hold(tid, cust["id"], expires_in=timedelta(minutes=5))
    assert _delete(other["headers"], hid).status_code == 403
    assert _hold_status(hid) == "active"


def test_release_other_customers_hold_404(setup, world):
    _, _, cust, tid = setup
    intruder = _make_user(world)
    hid = _make_hold(tid, cust["id"], expires_in=timedelta(minutes=5))
    assert _delete(intruder["headers"], hid).status_code == 404
    assert _hold_status(hid) == "active" and _counters(tid) == (2, 0)


def test_release_missing_hold_404(setup):
    _, _, cust, _ = setup
    assert _delete(cust["headers"], uuid.uuid4()).status_code == 404


def test_release_confirmed_409_and_unchanged(setup):
    _, _, cust, tid = setup
    hid = _make_hold(tid, cust["id"], qty=2, status="confirmed")
    assert _delete(cust["headers"], hid).status_code == 409
    assert _hold_status(hid) == "confirmed" and _counters(tid) == (0, 2)


def test_release_twice_does_not_decrement_twice(setup):
    _, _, cust, tid = setup
    hid = _make_hold(tid, cust["id"], qty=2, expires_in=timedelta(minutes=5))
    other = _make_hold(tid, cust["id"], qty=4, expires_in=timedelta(minutes=5))  # held = 6
    assert _delete(cust["headers"], hid).status_code == 200
    assert _delete(cust["headers"], hid).status_code == 200  # idempotent
    assert _counters(tid) == (4, 0)
    assert len(_audits(hid)) == 1 and _hold_status(other) == "active"


def test_release_of_overdue_active_hold_is_processed_as_expired(setup):
    _, _, cust, tid = setup
    hid = _make_hold(tid, cust["id"], qty=2, expires_in=timedelta(seconds=-5))
    assert _delete(cust["headers"], hid).status_code == 409
    assert _hold_status(hid) == "expired" and _counters(tid) == (0, 0)
    logs = _audits(hid)
    assert len(logs) == 1 and logs[0].action == "hold.expired" and logs[0].actor_id is None


def test_release_audit_failure_rolls_back(setup, monkeypatch):
    _, _, cust, tid = setup
    hid = _make_hold(tid, cust["id"], qty=2, expires_in=timedelta(minutes=5))
    monkeypatch.setattr(lifecycle, "AuditLog", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    r = TestClient(app, raise_server_exceptions=False).delete(f"/holds/{hid}", headers=cust["headers"])
    assert r.status_code == 500
    assert _hold_status(hid) == "active" and _counters(tid) == (2, 0)


# ---------- automatic expiry ----------
def _expire(tid, **kw):
    with SessionLocal() as db:
        return expire_due_holds(db, ticket_type_ids=[tid], **kw)


def test_expiry_processes_due_hold_once_with_system_audit(setup):
    _, _, cust, tid = setup
    hid = _make_hold(tid, cust["id"], qty=3)
    assert _expire(tid) == 1
    assert _expire(tid) == 0  # second sweep: nothing left, no second decrement
    assert _hold_status(hid) == "expired" and _counters(tid) == (0, 0)
    with SessionLocal() as db:
        assert db.get(Hold, hid).closed_at is not None
    logs = _audits(hid)
    assert len(logs) == 1 and logs[0].action == "hold.expired" and logs[0].actor_id is None


def test_expiry_ignores_unexpired_confirmed_released_expired(setup):
    _, _, cust, tid = setup
    fresh = _make_hold(tid, cust["id"], expires_in=timedelta(minutes=5))
    confirmed = _make_hold(tid, cust["id"], status="confirmed")
    released = _make_hold(tid, cust["id"], status="released")
    expired = _make_hold(tid, cust["id"], status="expired")
    before = _counters(tid)
    assert _expire(tid) == 0
    assert _counters(tid) == before == (2, 2)
    assert [_hold_status(h) for h in (fresh, confirmed, released, expired)] == ["active", "confirmed", "released", "expired"]


def test_expiry_batch_limit(setup):
    _, _, cust, tid = setup
    ids = [_make_hold(tid, cust["id"], qty=1) for _ in range(5)]
    assert _expire(tid, batch_size=2) == 2
    assert sum(_hold_status(h) == "active" for h in ids) == 3 and _counters(tid) == (3, 0)
    assert _expire(tid, batch_size=10) == 3
    assert _counters(tid) == (0, 0)


def test_multiple_workers_never_process_same_hold_twice(world):
    org = _make_user(world, "organizer")
    cust = _make_user(world)
    tickets = [_make_ticket(world, org["id"]) for _ in range(2)]
    ids = [_make_hold(tickets[i % 2], cust["id"], qty=1) for i in range(24)]
    barrier = threading.Barrier(4)

    def worker(_):
        barrier.wait(timeout=30)
        total = 0
        while True:
            with SessionLocal() as db:
                n = expire_due_holds(db, batch_size=3, ticket_type_ids=tickets)
            if n == 0:
                return total
            total += n

    with ThreadPoolExecutor(max_workers=4) as pool:
        totals = list(pool.map(worker, range(4)))
    assert sum(totals) == 24
    assert all(_counters(t) == (0, 0) for t in tickets)
    for h in ids:
        assert _hold_status(h) == "expired" and len(_audits(h)) == 1


# ---------- concurrency ----------

def test_release_waiting_for_row_lock_checks_expiry_after_lock(setup):
    """Expiry must be checked after the release request obtains the row lock."""
    _, _, customer, ticket_id = setup

    hold_id = _make_hold(
        ticket_id,
        customer["id"],
        qty=2,
        expires_in=timedelta(milliseconds=500),
    )

    pool = ThreadPoolExecutor(max_workers=1)

    try:
        with SessionLocal() as lock_db:
            lock_db.execute(
                select(Hold)
                .where(Hold.id == hold_id)
                .with_for_update()
            ).scalar_one()

            locker_pid = lock_db.execute(
                select(func.pg_backend_pid())
            ).scalar_one()

            future = pool.submit(
                _delete,
                customer["headers"],
                hold_id,
            )

            deadline = time.monotonic() + 10
            waiting = False

            while time.monotonic() < deadline:
                with SessionLocal() as monitor_db:
                    waiting = monitor_db.execute(
                        text("""
                            SELECT EXISTS (
                                SELECT 1
                                FROM pg_stat_activity
                                WHERE wait_event_type = 'Lock'
                                  AND state = 'active'
                                  AND pid <> :locker_pid
                                  AND query ILIKE '%holds%'
                            )
                        """),
                        {"locker_pid": locker_pid},
                    ).scalar_one()

                if waiting:
                    break

                time.sleep(0.05)

            assert waiting, "Release request never waited for the hold row lock"

            time.sleep(0.8)
            lock_db.commit()

        response = future.result(timeout=15)

        assert response.status_code == 409, response.text
        assert _hold_status(hold_id) == "expired"
        assert _counters(ticket_id) == (0, 0)

        logs = _audits(hold_id)
        assert len(logs) == 1
        assert logs[0].action == "hold.expired"
        assert logs[0].actor_id is None

    finally:
        pool.shutdown(wait=True)

def test_release_and_expiry_race_is_exactly_once(setup):
    _, _, cust, tid = setup
    # Expires ~300 ms after creation; both sides hammer the hold across that boundary.
    hid = _make_hold(tid, cust["id"], qty=2, expires_in=timedelta(milliseconds=300))
    _make_hold(tid, cust["id"], qty=5, expires_in=timedelta(minutes=10))  # bystander, must stay
    barrier = threading.Barrier(2)
    stop = time.monotonic() + 1.5

    def expirer():
        barrier.wait(timeout=30)
        while time.monotonic() < stop:
            _expire(tid)
            time.sleep(0.01)

    def releaser():
        barrier.wait(timeout=30)
        codes = []
        while time.monotonic() < stop:
            codes.append(_delete(cust["headers"], hid).status_code)
            time.sleep(0.01)
        return codes

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1, f2 = pool.submit(expirer), pool.submit(releaser)
        f1.result(); codes = f2.result()

    assert set(codes) <= {200, 409}
    held, sold = _counters(tid)
    assert held == 5 and sold == 0  # restored exactly once, never negative
    assert _hold_status(hid) in ("released", "expired")
    logs = _audits(hid)
    assert len(logs) == 1 and logs[0].action == f"hold.{_hold_status(hid)}"


def test_release_vs_expiry_on_already_due_hold(world):
    org = _make_user(world, "organizer")
    cust = _make_user(world)
    tid = _make_ticket(world, org["id"])
    for _ in range(15):
        hid = _make_hold(tid, cust["id"], qty=1)
        barrier = threading.Barrier(2)

        def a():
            barrier.wait(timeout=30); return _expire(tid)

        def b():
            barrier.wait(timeout=30); return _delete(cust["headers"], hid).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            fa, fb = pool.submit(a), pool.submit(b)
            fa.result(); fb.result()
        assert _counters(tid) == (0, 0)
        assert _hold_status(hid) == "expired" and len(_audits(hid)) == 1


# ---------- rollback ----------
def test_expiry_audit_failure_rolls_back(setup, monkeypatch):
    _, _, cust, tid = setup
    hid = _make_hold(tid, cust["id"], qty=2)
    monkeypatch.setattr(lifecycle, "AuditLog", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(RuntimeError):
        _expire(tid)
    assert _hold_status(hid) == "active" and _counters(tid) == (2, 0)
    assert _audits(hid) == []


def test_inventory_update_failure_leaves_hold_active(setup):
    _, _, cust, tid = setup
    # Deliberately inconsistent: active hold of 2 but held counter 0 -> restore must refuse.
    hid = _make_hold(tid, cust["id"], qty=2, fix_counters=False)
    with pytest.raises(InventoryInvariantError):
        _expire(tid)
    assert _hold_status(hid) == "active" and _counters(tid) == (0, 0)
    with SessionLocal() as db:
        assert db.get(Hold, hid).closed_at is None
    assert _audits(hid) == []


# ---------- validation and worker lifecycle ----------
@pytest.mark.parametrize("bad", [0, -1, True, 2.5, "3", None, lifecycle.MAX_BATCH_SIZE + 1])
def test_expire_due_holds_rejects_bad_batch_size(bad):
    with SessionLocal() as db:
        with pytest.raises(ValueError):
            expire_due_holds(db, batch_size=bad)


@pytest.mark.parametrize("bad", [0, -5, "abc", True, float("nan"), float("inf")])
def test_sweep_interval_must_be_positive(monkeypatch, bad):
    monkeypatch.setattr(worker, "_setting", lambda name, default: bad)
    with pytest.raises(ValueError):
        worker._sweep_interval()

    async def start():
        async with worker.expiry_lifespan(app):
            pass

    with pytest.raises(ValueError):
        asyncio.run(start())


def test_shutdown_waits_for_running_sweep(monkeypatch):
    started, finished = threading.Event(), threading.Event()

    def slow_sweep(stop=None):
        started.set()
        time.sleep(0.5)
        finished.set()
        return 0

    monkeypatch.setattr(worker, "sweep_once", slow_sweep)
    monkeypatch.setattr(worker, "_sweep_interval", lambda: 0.05)

    async def run():
        async with worker.expiry_lifespan(app):
            while not started.is_set():
                await asyncio.sleep(0.01)
        return finished.is_set()  # lifespan exit must have waited for the in-flight sweep

    assert asyncio.run(run()) is True


def test_worker_survives_sweep_failure(monkeypatch):
    calls = []

    def flaky_sweep(stop=None):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")
        return 0

    monkeypatch.setattr(worker, "sweep_once", flaky_sweep)
    monkeypatch.setattr(worker, "_sweep_interval", lambda: 0.05)

    async def run():
        async with worker.expiry_lifespan(app):
            await asyncio.sleep(0.4)

    asyncio.run(run())
    assert len(calls) >= 2  # failed once, kept running

