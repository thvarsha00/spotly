# AI Prompts & Engineering Log

This log records prompts, architectural decisions, technical reviews, and engineering corrections during the development of **Spotly** for the Snovasys Fresher Hiring Challenge 2026.

Repository: https://github.com/thvarsha00/spotly

---

## Status Summary

- **Completed and committed:**
  - `060b22c`: Phase 0 ? Project foundation.
  - `8851393`: Phase 1 ? PostgreSQL configuration and SQLAlchemy models.
  - `3477053`: Phase 2 ? Alembic initial schema migration.
  - `fd00a97`: Phase 3 ? Validated, idempotent event seed loader.
- **Implemented locally:**
  - `c91364b`: Phase 4 ? Authentication and authorization. Committed locally; not yet pushed.
  - Phase 5 ? Public events and ticket availability APIs. Implemented and tested locally; pending final review and commit.
- **Next required work:**
  - Organiser role, event ownership, and organiser-only event creation, as required by the official challenge.
- **Later work:**
  - Atomic holds and inventory protection.
  - Hold expiry and background cleanup.
  - Idempotent booking confirmation and cancellation.
  - Audit logging and inventory reconciliation.
  - React frontend, deployment, end-to-end testing, and final hardening.

---

## Entry 1: 2026-11-27 — Phase 0: Project Foundation Setup

- **Objective:** Establish the foundational directory structure, configuration templates, version control, and a verifiable minimal FastAPI backend with `/health`.
- **Prompt Summary:**
  Inspect project path `scratch/spotly`. Implement Phase 0: directory structure, `.gitignore`, `.env.example`, minimal FastAPI backend, `README.md`, `PROMPTS.md`, `docker-compose.yml`, empty `seed_data.json`, and verify `/health`. Do not rush or build ahead.
- **AI/Tool Output:**
  Created project skeleton files, established the Python virtual environment in `.venv` (project root), installed initial dependencies, and ran a test script verifying `GET /health` returned HTTP 200 with `{"status": "healthy", "service": "spotly-api", "version": "0.1.0"}`.
- **What Was Incomplete, Incorrect, or Needed Improvement:**
  1. The initial `.env.example` contained generic placeholders (`SECRET_KEY`, discrete Postgres variables) instead of the agreed architecture keys (`JWT_SECRET`, `JWT_EXPIRE_MINUTES`, `HOLD_TTL_SECONDS`, `MAX_QTY`, `SWEEP_INTERVAL_SECONDS`, `CORS_ORIGINS`).
  2. The initial `README.md` mentioned payment handling and refunds, which are strictly outside the challenge scope.
  3. `CORS_ORIGINS` was formatted as a plain string instead of a valid JSON array required by Pydantic Settings.
  4. Trailing spaces were detected on line 7 of `README.md` during inspection.
- **Developer Review & Actions:**
  - Directed the rewrite of `.env.example` to supply exact project keys with development defaults and `CORS_ORIGINS=["http://localhost:5173"]`.
  - Removed all out-of-scope payment, refund, organizer, and seat map references from `README.md`.
  - Cleaned trailing whitespace from `README.md` to ensure zero whitespace errors prior to committing.
- **Commit Link:**
  https://github.com/thvarsha00/spotly/commit/060b22c954546bf6fae4d77b83ea3504bf4cfa4f — *feat: initialize Spotly project foundation*

---

## Entry 2: 2026-11-27 — Phase 1: Database Connection Foundation & Port Conflict Triage

- **Objective:** Implement Pydantic v2 Settings and SQLAlchemy 2.0 engine targeting PostgreSQL, verify session dependency `get_db()`, and diagnose connection failure.
- **Prompt Summary:**
  Implement database configuration foundation (`config.py`, `db.py`) with PostgreSQL 16, Psycopg 3, and `pool_pre_ping=True`. Test with `SELECT 1`. Investigate and fix the resulting connection failure without deleting data or making assumptions.
- **AI/Tool Output:**
  Created `backend/app/config.py` and `backend/app/db.py`. However, Python execution failed with:
  `psycopg.OperationalError: connection failed: FATAL: password authentication failed for user "spotly_user"`
  even though the Docker container `spotly-postgres` reported healthy and authentication succeeded inside the container.
- **What Was Incomplete, Incorrect, or Needed Improvement:**
  - Initial assumption pointed toward bad container credentials.
  - Process investigation using `netstat` and PowerShell revealed two processes listening on port 5432: PID 8124 (`postgres.exe`, a pre-existing native Windows PostgreSQL 18 service) and PID 8464 (`com.docker.backend.exe`).
  - Windows was directing host loopback connections (`127.0.0.1:5432`) to the native Windows PostgreSQL service (where `spotly_user` did not exist) rather than Docker Desktop's port forwarder.
- **Developer Review & Actions:**
  - Evaluated the diagnostic findings and chose to remap the Docker host port rather than disrupting the host machine's native PostgreSQL service.
  - Updated `docker-compose.yml` to bind port `5433:5432`.
  - Updated `DATABASE_URL` default in `app/config.py` and `.env.example` to point to port 5433.
  - Recreated the Docker container and executed `SELECT 1` and `get_db()` against `spotly-postgres`, successfully returning `('spotly_db', 'spotly_user')`.
- **Commit Link:**
  https://github.com/thvarsha00/spotly/commit/8851393b0a76b26c53a3335c5fdd6e739b40cbe0 — *feat(db): add PostgreSQL configuration and SQLAlchemy models*

---

## Entry 3: 2026-11-27 — Phase 1: SQLAlchemy 2.0 Data Models & Inventory Safety Audit

- **Objective:** Create the 7 core SQLAlchemy 2.0 models with UUID primary keys, timezone-aware timestamps, integer paise pricing, and check constraints (`held + sold <= capacity`), followed by a read-only architectural safety audit.
- **Prompt Summary:**
  Implement SQLAlchemy 2.0 typed models with explicit naming conventions. Then perform a read-only engineering audit focusing on user/event deletion, inventory counter integrity, nullability, and redundant indexes.
- **AI/Tool Output:**
  Created model files under `backend/app/models/`. The architectural audit uncovered several critical referential integrity risks:
  1. `Hold.user_id` and `Booking.user_id` used `ON DELETE CASCADE` and ORM `cascade="all, delete-orphan"`. Deleting a user row would delete holds and bookings while leaving `ticket_types.held` and `ticket_types.sold` unchanged, permanently corrupting inventory counters.
  2. `TicketType.event_id` used `ON DELETE CASCADE`, risking historical ticket/sales deletion on event removal.
  3. Redundant indexes were created on `users.email` and `bookings.hold_id` where both `unique=True` and `index=True` were specified simultaneously.
- **Developer Review & Actions:**
  - Changed foreign key deletion behavior on `Hold.user_id`, `Booking.user_id`, `IdempotencyKey.user_id`, and `TicketType.event_id` from `CASCADE` to `RESTRICT`.
  - Removed `cascade="all, delete-orphan"` from relationships on `User` and `Event`.
  - Configured `passive_deletes="all"` on parent relationships so SQLAlchemy relies strictly on PostgreSQL's database-level `RESTRICT` enforcement instead of client-side cascading deletes or nullifications.
  - Removed duplicate `index=True` declarations from `users.email` and `bookings.hold_id`.
  - Verified metadata compilation and confirmed all 7 tables and 11 check constraints compiled valid PostgreSQL DDL.
- **Commit Link:**
  https://github.com/thvarsha00/spotly/commit/8851393b0a76b26c53a3335c5fdd6e739b40cbe0 — *feat(db): add PostgreSQL configuration and SQLAlchemy models*

---

## Entry 4: 2026-11-27 — Phase 2: Alembic Migration Foundation & Config Hardening

- **Objective:** Configure Alembic for SQLAlchemy 2.0 autogeneration, generate the initial baseline migration, and harden URL parsing.
- **Prompt Summary:**
  Initialize Alembic in `backend/`. Configure `env.py` to import `Base.metadata` and read `settings.DATABASE_URL` dynamically. Generate `initial_schema` migration containing all 7 tables, check constraints, foreign key deletion rules, and indexes. Do not apply migration yet. Harden `config.set_main_option` against percent-character interpolation.
- **AI/Tool Output:**
  Initialized Alembic, created `env.py`, generated revision `99dc9056b981_initial_schema.py`, and hardened the URL setting with `.replace("%", "%%")`.
- **What Was Incomplete, Incorrect, or Needed Improvement:**
  - Needed verification that autogeneration captured all explicit constraint naming conventions (`ck_`, `uq_`, `fk_`, `pk_`, `ix_`).
  - Needed verification that `upgrade()` and `downgrade()` were symmetrical and topological order respected foreign key dependencies.
- **Developer Review & Actions:**
  - Reviewed the generated migration script: confirmed 7 tables created in `upgrade()` and dropped in reverse order in `downgrade()`.
  - Verified `RESTRICT` on ticket types, holds, and bookings, and `SET NULL` on audit log actor IDs and idempotency hold IDs.
  - Verified all 11 check constraints were captured in the migration script.
  - Applied `alembic upgrade head` and verified against PostgreSQL that `alembic_version` updated to `99dc9056b981`.
- **Commit Link:**
  https://github.com/thvarsha00/spotly/commit/34770530b561c28c688d07e60ea9352e043003b1 — *feat(db): add initial Alembic schema migration*

---

## Entry 5: 2026-11-27 — Phase 3: Seed Data Architecture, Strict Types & Timezone Validation

- **Objective:** Author four fictional demo events with 8 ticket tiers in `seed_data.json` and build a strictly validated, idempotent CLI seed loader (`backend/app/seed.py`).
- **Prompt Summary:**
  Populate `seed_data.json` with 4 events (Hyderabad, Bengaluru, Chennai, Mumbai) and 2 ticket tiers each with prices in paise, future dates after 2026-12-04, and deterministic UUIDs. Create `backend/app/seed.py` that validates types, checks for conflicts on existing records without updating, and runs idempotently. Harden `are_datetimes_equal()` to reject naive datetimes and write unit tests.
- **AI/Tool Output:**
  Authored `seed_data.json` and `backend/app/seed.py`. Added `backend/tests/test_seed_validation.py` with 15 test cases verifying strict integer checks, naive timestamp rejections, duplicate detection, and UTC normalization.
- **What Was Incomplete, Incorrect, or Needed Improvement:**
  1. Python's `bool` is a subclass of `int` (`isinstance(False, int) == True`). Naive type checking would allow booleans as valid inventory counters (`held: false`). Strict validation was enforced via `type(val) is int`.
  2. Numeric strings (`"300"`) and floats (`499.50`) had to be rejected rather than coerced.
  3. `are_datetimes_equal()` initially had a fallback allowing naive datetimes to compare directly. This was hardened to raise `ValueError` whenever either datetime lacks timezone information (`tzinfo is None` or `utcoffset() is None`).
  4. Script execution when called as `python app/seed.py` failed due to missing module path; added `sys.path` bootstrapping so it works both via `python -m app.seed` and direct file execution.
- **Developer Review & Actions:**
  - Ran first seed execution: 4 events and 8 ticket tiers inserted into PostgreSQL.
  - Ran second seed execution: 0 inserted, 4 events skipped, 8 tiers skipped (confirmed exact value equality and zero duplicates).
  - Executed tests via `python -m pytest tests/test_seed_validation.py -v`: 15 passed in 4.64s.
  - Ran read-only SQL queries to verify prices stored in integer paise and all inventory counters initialized to 0.
- **Commit Link:**
  https://github.com/thvarsha00/spotly/commit/fd00a97ada2c861a223ab5c489452b4d7e0d3192 — *feat(seed): add validated idempotent event seed loader*

---

## Technical Architecture & Invariant Design Notes (Upcoming Phases)

### 1. Concurrency & Overselling Prevention (`holds` and `ticket_types`)
*Status: Database constraints are established. Atomic hold creation and concurrency-safe inventory updates remain planned future work.*
- **Problem:** Concurrent reservation requests attempting to claim the final available tickets must not oversell capacity.
- **Designed Strategy:**
  - Database check constraint `ck_ticket_types_inventory_counters_le_capacity` (`held + sold <= capacity`) provides absolute engine-level protection.
  - Application layer will use atomic SQL updates:
    ```sql
    UPDATE ticket_types
    SET held = held + :qty
    WHERE id = :ticket_type_id
      AND (capacity - held - sold) >= :qty;
    ```
  - PostgreSQL's conditional UPDATE performs the inventory check and increment atomically. Concurrent updates to the same ticket-type row are serialized through row-level locking, and PostgreSQL re-evaluates the WHERE condition after waiting. This prevents overselling without requiring coarse table-level locks.
  - A zero-row update means the requested inventory is unavailable, and the application will return HTTP 409 Conflict, subject to distinguishing missing or unpublished ticket types.
- **Implementation Note:** This transactional logic will be implemented in a future reservation-service phase, after organiser event creation is complete.

### 2. Strict Idempotency & Duplicate Prevention (`idempotency_keys`)
*Status: Schema constraints are established; transactional idempotency and booking service logic remain planned future work.*
- **Problem:** Network timeouts or client retries can result in duplicate bookings or repeated reservation operations.
- **Designed Strategy:**
  - Database-enforced uniqueness on `uq_idempotency_user_id_key` `(user_id, key)`.
  - In-flight requests insert a pending record (`response_status IS NULL`).
  - Concurrent duplicate requests with the same `(user_id, key)` will encounter a unique-key conflict and wait for the in-flight transaction to commit or roll back.
  - Once committed, duplicate requests read the existing idempotency record:
    - If the request hash matches, the stored response (`response_status`, `response_body`) is replayed directly.
    - If the request hash differs (attempting to reuse an existing key with different parameters), the service immediately rejects it with HTTP 409 Conflict.
- **Implementation Note:** This will be implemented as dedicated transactional service logic within the future reservation endpoints.
## Entry 6: 2026-11-27 — Phase 4: Authentication & Authorization

- **Objective:** Implement secure customer authentication, JWT-based sessions, and database-backed role authorization.
- **Implementation:**
  - Added customer registration and login endpoints.
  - Passwords are hashed and verified using bcrypt; plaintext passwords are never stored.
  - Added JWT creation and validation with subject, issued-at, and expiry claims.
  - User identity and role are loaded from PostgreSQL on authenticated requests, so database role changes take effect immediately.
  - Public registration always creates a customer. Clients cannot assign themselves admin privileges.
  - Added duplicate-registration conflict handling, generic login errors, dummy password verification for unknown email addresses, and UTF-8 password byte-length validation.
  - Hardened production JWT secret validation and ensured configuration errors do not reveal secret values.
- **Verification:** 47 tests passed with one non-blocking Starlette/AnyIO deprecation warning.
- **Commit:** `c91364b67ba519e2ed2558b2be7ed91d39069cad`
- **Repository status:** Committed locally; not yet pushed to GitHub.

---

## Entry 7: 2026-11-28 — Phase 5: Public Events & Ticket Availability API

- **Objective:** Implement public event discovery and ticket-tier availability endpoints without exposing internal inventory state.
- **Implementation:**
  - Added public `GET /events` with pagination (`limit` and `offset`).
  - Added public `GET /events/{event_id}` for individual event details.
  - Both endpoints return published events only. Draft and nonexistent event details return the same 404 response.
  - Ticket availability is calculated exactly as `capacity - held - sold`.
  - Public ticket-tier responses exclude `capacity`, `held`, and `sold`; public event responses exclude `status` and `created_at`.
  - Used SQLAlchemy `selectinload` to avoid N+1 queries when loading ticket tiers.
  - Events are sorted deterministically by start time and event ID.
  - Added isolated tests using unique event and ticket-tier UUIDs, with cleanup restricted to test-created records.
  - Registered the events router in `backend/app/main.py`.
- **Engineering correction:** An initial availability calculation used `max(0, capacity - held - sold)`. This was corrected to the exact subtraction without clamping. Clamping could hide an inventory invariant violation instead of exposing it.
- **Verification:**
  - Phase 5 event tests: 14 passed.
  - Full backend regression suite: 61 passed, 0 failures, with one non-blocking Starlette/AnyIO deprecation warning.
  - `git diff --check` completed without whitespace errors after cleanup.
- **Commit:** Pending final review and approval. No commit hash or link exists yet.

---

## Upcoming Official Challenge Requirement: Organiser Event Creation

The official Snovasys problem statement requires an organiser to create events. Public event browsing does not satisfy this requirement by itself.

Planned work:
- Introduce an `organizer` user role.
- Associate each event with its organiser using an ownership foreign key.
- Define a safe organiser provisioning process. Public registration must not allow users to assign themselves privileged roles.
- Implement organiser-only event creation and server-side ownership authorization.
- Retain appropriate admin oversight.
- Add the required Alembic migration, validation, and authorization tests.

These features are not implemented yet and must not be represented as completed.

---

## Updated Implementation Roadmap

- Phase 0: Project foundation — committed.
- Phase 1: PostgreSQL configuration and SQLAlchemy models — committed.
- Phase 2: Alembic initial migration — committed.
- Phase 3: Validated seed data — committed.
- Phase 4: Authentication and authorization — committed locally; not yet pushed.
- Phase 5: Public events and ticket availability APIs — implemented locally; pending final review and commit.
- Next: Organiser role, event ownership, and organiser event creation.
- Later: Atomic holds and inventory protection, hold expiry, idempotent booking confirmation, cancellation, audit logging, reconciliation, frontend, deployment, and final hardening.
