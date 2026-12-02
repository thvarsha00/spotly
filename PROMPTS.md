# Spotly — AI Development & Engineering Log

**Project:** Spotly
**Tagline:** Find your event. Claim your spot.
**Challenge:** Snovasys Fresher Hiring Challenge 2026
**Repository:** https://github.com/thvarsha00/spotly
**Stack:** FastAPI, Python, PostgreSQL, SQLAlchemy 2, Alembic, Pydantic v2, React, Vite, pytest

---

## 1. Project Objective

Build and deploy a reliable event booking platform that allows customers to discover events, check ticket availability, temporarily reserve tickets, and confirm bookings.

The system must protect ticket inventory under concurrent requests and prevent duplicate bookings.

The implementation prioritizes database-level correctness, authorization, transaction safety, and maintainability rather than relying only on frontend validation.

## 2. Technology Stack

### Backend
- Python 3.10
- FastAPI
- SQLAlchemy 2
- PostgreSQL
- Alembic
- Pydantic v2
- JWT authentication
- bcrypt password hashing
- pytest

### Frontend
- React
- Vite

### Development and deployment
- Git and GitHub
- PostgreSQL
- Docker Compose for local database setup
- Render for backend and database hosting
- Vercel for frontend hosting

---

## 3. Architecture Decisions

### 3.1 Repository structure

The project follows a monorepo structure:

- `backend/` — FastAPI application, database models, migrations, scripts, and tests.
- `frontend/` — React application.
- `PROMPTS.md` — AI-assisted development and engineering decision log.
- `README.md` — Project documentation.

### 3.2 Database

PostgreSQL is the source of truth for application data and booking inventory.

SQLAlchemy 2 is used for database access and Alembic manages schema migrations.

Database constraints and transactional operations protect important business rules.

### 3.3 User roles

The platform supports three roles:

- `customer` — Browse events, reserve tickets, and manage personal bookings.
- `organizer` — Create and manage events they own.
- `admin` — Manage organizer privileges and perform administrative operations.

Public registration must always create a customer account. Privileged roles cannot be assigned through public registration.

### 3.4 Ticket inventory

The platform uses general-admission ticket tiers rather than individually assigned seats.

Each ticket tier maintains:

- Capacity
- Held quantity
- Sold quantity

Available inventory is calculated as:

`available = capacity - held - sold`

The database must prevent inventory from becoming negative or exceeding capacity.

### 3.5 Reservation policy

- Customers can reserve one or more tickets.
- Temporary holds have a short time-to-live.
- The configured hold duration is five minutes.
- Expired or released holds must return inventory.
- Booking confirmation must be idempotent.
- Customers can only manage their own holds and bookings.
- Cancellation must return sold inventory exactly once.

### 3.6 Seed events

The initial development seed data contains four events and eight ticket tiers:

| Event | Ticket tier | Price | Capacity |
|---|---|---:|---:|
| Hyderabad Music Fest | General | ₹499 | 300 |
| Hyderabad Music Fest | VIP | ₹999 | 50 |
| FutureTech Summit | Standard | ₹399 | 250 |
| FutureTech Summit | Premium | ₹899 | 75 |
| The Comedy Room | General | ₹299 | 200 |
| The Comedy Room | Front Row | ₹599 | 40 |
| Creative Canvas | Standard | ₹199 | 150 |
| Creative Canvas | Premium | ₹399 | 50 |

Existing seed events are initially unassigned to an organizer. They are retained when the organizer ownership migration is applied.

---

## 4. Critical Challenge Requirements

The official challenge requires:

1. User registration and login.
2. Organizer event creation with fixed capacity.
3. Public event discovery and availability.
4. Temporary ticket holds with visible expiry.
5. Idempotent booking confirmation.
6. Cancellation and automatic expiry with inventory release.
7. A user's own booking history.

### Critical correctness guarantees

**G1 — No overselling**

Concurrent reservations must not exceed available ticket inventory. The database must enforce this through conditional updates, row locking, or equivalent database-level protection.

**G2 — Automatic hold expiry**

Expired holds must release their inventory. Expiry cannot depend exclusively on a user manually refreshing the page.

**G3 — Idempotent confirmation**

Repeating a confirmation request with the same idempotency key and request must return the original result without creating another booking.

**G4 — Ownership authorization**

A user must not be able to confirm, release, or cancel another user's reservation by changing an identifier in the request.

**G5 — Exact inventory reconciliation**

The inventory counters must always satisfy:

`available = capacity - held - sold`

Active holds and confirmed bookings must agree with the corresponding inventory counters.

---

## 5. Engineering Design: Inventory Concurrency

### 5.1 Atomic inventory reservation

The reservation operation uses a conditional PostgreSQL update:

```sql
UPDATE ticket_types
SET held = held + :quantity
WHERE id = :ticket_type_id
  AND capacity - held - sold >= :quantity
RETURNING id;
```

The inventory check and increment occur in one atomic database operation.

Concurrent updates to the same ticket-type row are serialized through PostgreSQL row-level locking. PostgreSQL re-evaluates the `WHERE` condition after waiting for a conflicting update.

This prevents two concurrent requests from successfully reserving the same remaining inventory.

A zero-row update indicates that inventory could not be reserved. The application distinguishes missing or unpublished ticket types from insufficient inventory before returning the appropriate response.

### 5.2 Hold expiry and inventory release

The hold lifecycle is designed around guarded state transitions.

A hold can transition from active to:

- Confirmed
- Released
- Expired

Inventory must be returned only when the active state transition succeeds.

Expiry uses the database clock rather than relying on application-server clocks.

A background sweeper is planned to process expired holds in batches using `FOR UPDATE SKIP LOCKED`.

The intended lock order is:

1. Lock hold records.
2. Lock affected ticket inventory rows in sorted ticket-type order.
3. Perform guarded state transitions and inventory updates.
4. Commit the transaction.

This reduces the risk of duplicate releases and deadlocks.

### 5.3 Idempotency and duplicate prevention

The `idempotency_keys` table uses a database-enforced unique constraint:

`uq_idempotency_user_id_key`

The uniqueness scope is `(user_id, key)`.

The intended confirmation process:

1. Insert a pending idempotency record.
2. Handle concurrent duplicate requests through the unique constraint.
3. Compare the request hash when an existing key is found.
4. Replay the stored response if the request hash matches.
5. Return HTTP 409 if the same key is reused with different request parameters.
6. Store the final response status and body in the same transaction as the booking operation.

An expired confirmation response must also be stored so retries with the same key receive the same result.

### 5.4 Ownership and authorization

Authenticated identity is derived from the JWT and verified against the database.

Roles are loaded from PostgreSQL on authenticated requests rather than trusted from JWT role claims.

All user-specific hold and booking operations must include ownership restrictions in their database queries.

A missing record and another user's record should not expose each other's existence.

---

## 6. Development Phases

### Phase 0 — Project Foundation

**Status: Completed and committed**

Implementation:
- Created the monorepo structure.
- Added `.gitignore`.
- Added `.env.example`.
- Added Docker Compose configuration.
- Created initial README and PROMPTS.md.
- Added a minimal FastAPI application with a health endpoint.

Verification:
- Backend application starts successfully.
- Health endpoint responds successfully.

Commit: `060b22c`

### Phase 1 — PostgreSQL Configuration and SQLAlchemy Models

**Status: Completed and committed**

Implementation:
- Added application configuration.
- Added PostgreSQL database connection management.
- Added SQLAlchemy 2 model definitions.
- Added UUID identifiers and PostgreSQL-specific types where appropriate.
- Added database relationships, constraints, and indexes.
- Kept real environment secrets outside Git.

Verification:
- PostgreSQL connection established successfully.
- `SELECT 1` executed successfully.
- Database models loaded successfully.

Commit: `8851393`

### Phase 2 — Initial Alembic Migration

**Status: Completed and committed**

Implementation:
- Configured Alembic.
- Added the initial database migration.
- Created the initial schema from SQLAlchemy models.

Verification:
- Migration upgrade completed successfully.
- Initial database revision: `99dc9056b981`.
- `alembic check` reported no new upgrade operations.

Commit: `3477053`

### Phase 3 — Validated Seed Data

**Status: Completed and committed**

Implementation:
- Added four development events and eight ticket tiers.
- Implemented strict JSON validation.
- Added UUID duplicate validation.
- Added timezone-aware timestamp validation.
- Added inventory and event-status validation.
- Implemented insert-only, idempotent seed loading.
- Existing matching records are skipped.
- Conflicting existing records cause an error instead of being silently overwritten.
- Seed insertion runs within a transaction.

Verification:
- First seed run inserted four events and eight ticket tiers.
- Second seed run inserted zero records and skipped all existing records.
- Fifteen seed-validation tests passed.

Commit: `fd00a97`

### Documentation — Engineering Log

**Status: Committed**

Implementation:
- Added the initial engineering log.
- Recorded important AI-assisted development decisions and corrections.

Commit: `c7798b5`

### Phase 4 — Authentication and Authorization

**Status: Implemented, tested, and committed locally**

Implementation:
- Added customer registration.
- Added login and JWT access-token generation.
- Added bcrypt password hashing and verification.
- Added authenticated `/auth/me`.
- Added an admin verification endpoint.
- Added database-backed user identity and role loading.
- Prevented public registration from assigning privileged roles.
- Added duplicate-registration conflict handling.
- Added generic login errors to avoid revealing whether an email exists.
- Added dummy password verification for unknown email addresses.
- Added password UTF-8 byte-length validation.
- Added JWT subject validation and expiry handling.
- Added production JWT secret validation.
- Ensured configuration errors do not reveal secret values.

Engineering corrections:
- Password validation uses UTF-8 byte length, not only character count.
- Passwords are not stripped or trimmed.
- User roles are read from the database on authenticated requests, allowing role changes to take effect immediately.

Verification:
- 47 backend tests passed at the Phase 4 checkpoint.
- No test failures.
- One non-blocking Starlette/AnyIO deprecation warning.

Commit: `c91364b67ba519e2ed2558b2be7ed91d39069cad`

Repository status: Committed locally; not yet pushed to GitHub.

### Phase 5 — Public Events and Ticket Availability API

**Status: Implemented, tested, and committed locally**

Implementation:
- Added public `GET /events`.
- Added public `GET /events/{event_id}`.
- Added pagination using `limit` and `offset`.
- Restricted public event discovery to published events.
- Draft and nonexistent event details return the same 404 response.
- Added ticket availability calculation.
- Excluded internal inventory counters from public responses.
- Excluded internal event status and creation metadata from public responses.
- Used SQLAlchemy `selectinload` to avoid N+1 queries when loading ticket tiers.
- Added deterministic event ordering by start time and event ID.
- Registered the events router in the FastAPI application.

Engineering correction:
- An initial availability calculation used `max(0, capacity - held - sold)`.
- This was corrected to exact subtraction.
- Clamping could hide an inventory invariant violation rather than expose it.

Verification:
- Phase 5 event tests: 14 passed.
- Full backend regression suite at that checkpoint: 61 passed.
- Zero test failures.
- One non-blocking Starlette/AnyIO deprecation warning.

Commit: `a53ecb6`

Repository status: Committed locally; not yet pushed to GitHub.

### Phase 6 — Organizer Role, Event Ownership Foundation, and Admin Promotion

**Status: Implemented, tested, and committed locally**

Objective:

Establish controlled organizer provisioning, database-backed event ownership, and admin oversight.

Implementation:
- Added the `organizer` role to the database user-role constraint.
- Added nullable `events.organizer_id`.
- Added a foreign key from event ownership to users.
- Added an index on `events.organizer_id`.
- Preserved existing seeded events without assigning artificial owners.
- Added the Alembic migration for organizer role support and event ownership.
- Added `require_organizer`, allowing organizers and admins while rejecting customers.
- Added an admin-only endpoint to promote customers to organizers.
- Added audit logging for organizer promotions.
- Recorded the role change and audit record in the same database transaction.
- Added a guarded admin bootstrap script.
- The bootstrap script prevents duplicate admin creation and refuses to reuse an existing account email.
- Added six tests for organizer promotion and authorization.

Engineering decisions:
- Public registration remains customer-only.
- Organizer privileges are granted through an authenticated admin operation.
- Event ownership is nullable for backward compatibility with existing seed data.
- Existing events remain unchanged during the migration.
- The database migration was applied successfully.

Verification:
- Alembic current revision: `6fc6c0b7b1e1`.
- `alembic check` reported no new upgrade operations.
- Phase 6 admin tests: 6 passed.
- Full backend regression suite at the Phase 6 checkpoint: 67 passed, 0 failures.
- One non-blocking Starlette/AnyIO deprecation warning.

Commit: `938753f` — `feat(admin): add organizer role and promotion`.

Repository status: Committed locally; not yet pushed to GitHub.

### Phase 7 — Organizer Event Creation and Atomic Ticket Tier Initialization

**Status: Implemented, tested, and committed locally**

Objective:

Allow authorized organizers and administrators to create draft events with an initial ticket tier in a single database transaction.

Implementation:
- Added `POST /events`.
- Required organizer or admin authorization.
- Assigned `organizer_id` from the authenticated user's database record.
- Prevented clients from controlling internal fields.
- Explicitly set newly created events to `draft`.
- Created the event and its initial ticket tier in one database transaction.
- Initialized `held` and `sold` to zero.
- Added rollback handling for transaction failures.
- Preserved existing public event listing and detail endpoints.
- Added strict integer validation for `price_paise` and `capacity`.
- Added validation for event dates, required fields, string lengths, and unexpected request fields.
- Added tests for authorization, ownership, validation, inventory initialization, and rollback.

Engineering corrections:
1. Ticket price and capacity needed strict integer validation to reject booleans and floats.
2. Unexpected request fields needed to be rejected, including attempts to provide `organizer_id`, `status`, `held`, or `sold`.
3. Event ownership needed to come from the authenticated user rather than client input.
4. Newly created events must always start as drafts.
5. Event and initial ticket-tier creation must be atomic.
6. Event start times must be timezone-aware and in the future.

Verification:
- Event creation tests: 19 passed.
- Complete backend regression suite: 86 passed, 0 failed.
- A simulated commit-failure test verified that the event is not persisted when ticket-tier creation fails.
- `git diff --check` completed without errors.
- One non-blocking Starlette/AnyIO deprecation warning remained.

Commit: `b10a39f` — `feat(events): add organizer event creation`.

Repository status: Committed locally; not yet pushed to GitHub.

**Remaining work:** Ownership-enforced event update and management operations have not yet been implemented. Event creation ownership does not by itself complete all organizer event-management requirements.

### Phase 8A — Atomic Ticket Hold Creation

**Status: Implemented, tested, reviewed, and awaiting explicit commit approval**

Objective:

Implement `POST /holds` to reserve ticket inventory safely using a PostgreSQL conditional update, with hold creation and audit logging in the same transaction.

Implementation:
- Added `backend/app/api/holds.py`.
- Added `backend/app/schemas/holds.py`.
- Added `backend/tests/test_holds.py`.
- Registered the holds router in `backend/app/main.py`.
- Added strict request validation.
- Restricted hold creation to authenticated customers.
- Used the authenticated database user's ID rather than accepting a user ID from the request.
- Required the associated event to be published.
- Reserved inventory using one conditional PostgreSQL `UPDATE`.
- Used `RETURNING` to determine whether the reservation succeeded.
- Created the hold and audit record in the same transaction as the inventory update.
- Used PostgreSQL `now() + interval '5 minutes'` for hold expiry.
- Returned 404 for missing or unpublished ticket tiers and 409 for insufficient inventory.
- Added transaction rollback handling.

### Concurrency design (G1)

The reservation operation checks:

`held + sold + requested_quantity <= capacity`

and increments `held` in the same conditional database update.

No read-then-update reservation or application-level mutex is used.

PostgreSQL row locking and predicate re-evaluation protect against concurrent overselling.

### Request and response validation

- Request contains `ticket_type_id` and `qty`.
- Quantity must be a strict integer between 1 and 10.
- Booleans, floats, and unexpected fields are rejected.
- The response includes the hold ID, ticket type ID, quantity, status, expiry, and creation time.
- Internal user and inventory fields are not exposed in the response.

### Engineering corrections and integration

1. The supplied ZIP did not include the `main.py` router registration change, so the holds router had to be registered manually.
2. During manual integration, the admin router was briefly registered twice. This was corrected before testing.
3. No application-code correction was required after the focused and complete test suites passed.

### Developer review and verification

- Reviewed the supplied hold schema, endpoint, and tests before copying them into the project.
- Added the three files and registered `holds_router` in `backend/app/main.py`.
- Verified Python syntax using `py_compile`.
- Ran the focused hold test suite: **22 passed**.
- Ran the complete backend test suite: **108 passed, 0 failed**.
- The concurrency test passed, verifying successful reservations did not exceed available capacity and that the final held inventory matched active holds.
- Verified rollback behavior and audit logging through the tests.
- One non-blocking Starlette/AnyIO deprecation warning remained.

**Current scope limitation:**

Phase 8A implements hold creation only. It does not yet implement hold release, expiry processing, booking confirmation, cancellation, or idempotency.

Commit: Pending developer review and explicit commit approval.

Repository status: Local changes only; not committed or pushed.

---

## 7. Remaining Official Challenge Requirements

The following work remains before the challenge can be considered complete.

### Organizer event management
- Implement ownership-enforced event update and management operations.
- Verify organizers cannot modify or manage events belonging to other organizers.
- Allow appropriate admin oversight.
- Add ownership and authorization tests.

### Hold lifecycle
- Implement hold release.
- Implement automatic expiry processing.
- Return inventory exactly once when a hold expires or is released.
- Add tests for expiry boundaries, repeated release attempts, and inventory reconciliation.

### Booking confirmation
- Implement confirmation of an active hold.
- Move inventory from held to sold atomically.
- Implement idempotency using the existing idempotency-key model.
- Handle concurrent requests using the same key.
- Reject reuse of the same key with different request parameters.
- Store and replay the original result.

### Cancellation and booking history
- Implement booking cancellation.
- Return sold inventory exactly once.
- Enforce ownership checks.
- Implement the user's booking history endpoint.

### Frontend and deployment
- Integrate the React frontend with the completed backend APIs.
- Implement authentication, event discovery, ticket selection, temporary holds, and booking views.
- Deploy the backend and frontend.
- Configure production database access and environment variables.
- Perform end-to-end verification using the deployed application.

These requirements must not be represented as completed until implemented and tested.

---

## 8. Updated Implementation Roadmap

| Phase | Work | Status |
|---|---|---|
| Phase 0 | Project foundation | Completed |
| Phase 1 | PostgreSQL and SQLAlchemy models | Completed |
| Phase 2 | Initial Alembic migration | Completed |
| Phase 3 | Validated seed data | Completed |
| Phase 4 | Authentication and authorization | Implemented, tested, committed locally |
| Phase 5 | Public events and availability API | Implemented, tested, committed locally |
| Phase 6 | Organizer role, event ownership foundation, admin promotion | Implemented, tested, committed locally |
| Phase 7 | Organizer event creation and initial ticket tier | Implemented, tested, committed locally |
| Phase 8A | Atomic ticket hold creation | Implemented, tested, and committed |
| Phase 8B | Hold release and automatic expiry | Implemented, tested, and committed |
| Phase 9 | Idempotent booking confirmation | Implemented, tested, and committed |
| Phase 10 | Booking cancellation and user booking history | Implemented, tested, and committed |
| Phase 11 | Audit logs and inventory reconciliation APIs | Partially implemented; audit logging exists, inventory reconciliation APIs remain pending |
| Phase 12 | Remaining organizer event management | Partially implemented; organizer applications and event moderation are implemented |
| Phase 13 | React frontend integration | Implemented and committed; frontend build verified |
| Phase 14 | Deployment and production hardening | Deployment configured; final production verification pending |
| Phase 15 | Final testing and challenge submission | Pending |

---

## 9. Testing Strategy

Testing uses PostgreSQL-backed integration tests where database behavior matters.

### Implemented test coverage

- Customer registration and login.
- Password hashing and validation.
- JWT validation and authorization.
- Database-backed role changes.
- Public event visibility.
- Ticket availability calculations.
- Pagination and validation.
- Seed data validation.
- Organizer promotion.
- Audit logging.
- Role-based endpoint protection.
- Missing-user and duplicate-promotion handling.
- Organizer/admin event creation.
- Event ownership assignment.
- Event and ticket-tier transaction rollback.
- Atomic ticket hold creation.
- Hold expiry timestamp calculation.
- Insufficient inventory handling.
- Hold authorization and request validation.
- Hold audit logging and rollback.
- Concurrent hold creation against limited inventory.

### Historical verification checkpoints

**Phase 8A**
- Focused tests: 22 passed, 0 failed.
- Complete backend suite at that checkpoint: 108 passed, 0 failed.

**Phase 8B (2026-11-29)**
- Focused hold lifecycle tests: 34 passed, 0 failed.
- Complete backend suite: 142 passed, 0 failed.
- One non-blocking Starlette/AnyIO deprecation warning remained.

These are historical test results. They do not imply that the full suite was rerun during the December 1–2 documentation update.

### Planned critical booking tests

- Concurrent reservations against limited inventory.
- Randomized ticket quantities.
- Automatic expiry and inventory release.
- Concurrent confirmation using the same idempotency key.
- Reuse of an idempotency key with a different request.
- Different idempotency keys attempting to confirm the same hold.
- Cross-user access attempts.
- Expired hold confirmation.
- Duplicate cancellation.
- Transaction rollback.
- Inventory reconciliation.
- Deadlock stress testing.

Critical concurrency tests must use independent database sessions and real PostgreSQL transactions.

---

## 10. Development and Repository Rules

- Keep the GitHub repository private until the challenge deadline requires publication.
- Maintain genuine and regular commit history.
- Do not commit `.env` files or real secrets.
- Commit `.env.example` instead of actual credentials.
- Keep `PROMPTS.md` updated throughout AI-assisted development.
- Record important prompts, implementation mistakes, and corrections.
- Do not claim a feature is complete without implementation and verification.
- Do not claim a test validates behavior that it does not directly cover.
- Preserve existing data during schema changes unless a migration explicitly requires otherwise.
- Use database-level protections for critical booking invariants.
- Do not push unreviewed code.
- Review staged changes before committing.
- Keep backup and unrelated files out of commits.

---

## 11. AI-Assisted Development Log

This document records significant AI-assisted development work, engineering decisions, and corrections.

For each major implementation phase, record:

1. The objective and prompt.
2. The proposed implementation.
3. Important mistakes or risks identified.
4. Corrections made and why.
5. Tests and verification results.
6. The resulting commit reference, when committed.

AI assistance is used as a development aid. The implementation must still be understood, reviewed, tested, and explainable by the project author.

---

### Entry 1: 2026-11-27 — Phase 0: Project Foundation Setup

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

### Entry 2: 2026-11-27 — Phase 1: Database Connection Foundation & Port Conflict Triage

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
  - Windows was directing host loopback connections (`127.0.0.1:5432`) to the native Windows PostgreSQL service rather than Docker Desktop's port forwarder.

- **Developer Review & Actions:**
  - Evaluated the diagnostic findings and chose to remap the Docker host port rather than disrupting the host machine's native PostgreSQL service.
  - Updated `docker-compose.yml` to bind port `5433:5432`.
  - Updated `DATABASE_URL` default in `app/config.py` and `.env.example` to point to port 5433.
  - Recreated the Docker container and executed `SELECT 1` and `get_db()` against `spotly-postgres`, successfully returning `('spotly_db', 'spotly_user')`.

- **Commit Link:**
  https://github.com/thvarsha00/spotly/commit/8851393b0a76b26c53a3335c5fdd6e739b40cbe0 — *feat(db): add PostgreSQL configuration and SQLAlchemy models*

---

### Entry 3: 2026-11-27 — Phase 1: SQLAlchemy 2.0 Data Models & Inventory Safety Audit

- **Objective:** Create the seven core SQLAlchemy models with UUID primary keys, timezone-aware timestamps, integer paise pricing, and check constraints (`held + sold <= capacity`), followed by a read-only architectural safety audit.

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
  - Verified metadata compilation and confirmed all seven tables and eleven check constraints compiled valid PostgreSQL DDL.

- **Commit Link:**
  https://github.com/thvarsha00/spotly/commit/8851393b0a76b26c53a3335c5fdd6e739b40cbe0 — *feat(db): add PostgreSQL configuration and SQLAlchemy models*

---

### Entry 4: 2026-11-27 — Phase 2: Alembic Migration Foundation & Config Hardening

- **Objective:** Configure Alembic for SQLAlchemy 2.0 autogeneration, generate the initial baseline migration, and harden URL parsing.

- **Prompt Summary:**
  Initialize Alembic in `backend/`. Configure `env.py` to import `Base.metadata` and read `settings.DATABASE_URL` dynamically. Generate revision `99dc9056b981_initial_schema.py` containing all seven tables, check constraints, foreign key deletion rules, and indexes. Harden `config.set_main_option` against percent-character interpolation.

- **AI/Tool Output:**
  Initialized Alembic, created `env.py`, generated revision `99dc9056b981_initial_schema.py`, and hardened the URL setting with `.replace("%", "%%")`.

- **What Was Incomplete, Incorrect, or Needed Improvement:**
  - Needed verification that autogeneration captured all explicit constraint naming conventions (`ck_`, `uq_`, `fk_`, `pk_`, `ix_`).
  - Needed verification that `upgrade()` and `downgrade()` were symmetrical and topological order respected foreign key dependencies.

- **Developer Review & Actions:**
  - Reviewed the generated migration script: confirmed seven tables created in `upgrade()` and dropped in reverse order in `downgrade()`.
  - Verified `RESTRICT` on ticket types, holds, and bookings, and `SET NULL` on audit log actor IDs and idempotency hold IDs.
  - Verified all eleven check constraints were captured in the migration script.
  - Applied `alembic upgrade head` and verified against PostgreSQL that `alembic_version` updated to `99dc9056b981`.

- **Commit Link:**
  https://github.com/thvarsha00/spotly/commit/34770530b561c28c688d07e60ea9352e043003b1 — *feat(db): add initial Alembic schema migration*

---

### Entry 5: 2026-11-27 — Phase 3: Seed Data Architecture, Strict Types & Timezone Validation

- **Objective:** Author four fictional demo events with eight ticket tiers in `seed_data.json` and build a strictly validated, idempotent CLI seed loader (`backend/app/seed.py`).

- **Prompt Summary:**
  Populate `seed_data.json` with four events and two ticket tiers each with prices in paise, future dates after 2026-12-04, and deterministic UUIDs. Create `backend/app/seed.py` that validates types, checks for conflicts on existing records without updating, and runs idempotently. Harden `are_datetimes_equal()` to reject naive datetimes and write unit tests.

- **AI/Tool Output:**
  Authored `seed_data.json` and `backend/app/seed.py`. Added `backend/tests/test_seed_validation.py` with fifteen test cases verifying strict integer checks, naive timestamp rejections, duplicate detection, and UTC normalization.

- **What Was Incomplete, Incorrect, or Needed Improvement:**
  1. Python's `bool` is a subclass of `int` (`isinstance(False, int) == True`). Naive type checking would allow booleans as valid inventory counters (`held: false`). Strict validation was enforced via `type(val) is int`.
  2. Numeric strings (`"300"`) and floats (`499.50`) had to be rejected rather than coerced.
  3. `are_datetimes_equal()` initially had a fallback allowing naive datetimes to compare directly. This was hardened to raise `ValueError` whenever either datetime lacks timezone information (`tzinfo is None` or `utcoffset() is None`).
  4. Script execution when called as `python app/seed.py` failed due to missing module path; added `sys.path` bootstrapping so it works both via `python -m app.seed` and direct file execution.

- **Developer Review & Actions:**
  - Ran first seed execution: four events and eight ticket tiers inserted into PostgreSQL.
  - Ran second seed execution: zero inserted, four events skipped, eight tiers skipped (confirmed exact value equality and zero duplicates).
  - Executed tests via `python -m pytest tests/test_seed_validation.py -v`: fifteen passed.
  - Ran read-only SQL queries to verify prices stored in integer paise and all inventory counters initialized to zero.

- **Commit Link:**
  https://github.com/thvarsha00/spotly/commit/fd00a97ada2c861a223ab5c489452b4d7e0d3192 — *feat(seed): add validated idempotent event seed loader*

---

### Entry 6: 2026-11-28 — Phase 4: Authentication and Authorization

- **Objective:** Implement secure customer registration, login, JWT authentication, current-user retrieval, and server-side role authorization.

- **Prompt Summary:**
  Build the authentication layer using FastAPI, Pydantic v2, SQLAlchemy, bcrypt password hashing, and JWT access tokens. Enforce strict request validation, prevent users from assigning privileged roles during registration, and verify authorization against the current database user.

- **AI/Tool Output:**
  Implemented password hashing and verification, JWT creation and decoding, registration and login endpoints, the `/auth/me` endpoint, and reusable authentication and admin dependencies.

- **What Was Incomplete, Incorrect, or Needed Improvement:**
  1. Registration needed to reject extra fields so a client could not register directly as an organizer or admin.
  2. Password validation needed to account for bcrypt's 72-byte input limit, not just character count.
  3. Authentication needed to distinguish expired tokens from invalid tokens while returning safe HTTP errors.
  4. Authorization needed to load the current user from PostgreSQL rather than trusting a role claim supplied in a token.

- **Developer Review & Actions:**
  - Enforced strict request schemas and customer-only public registration.
  - Added password length and UTF-8 byte validation.
  - Added generic login failure responses and dummy password verification for unknown email addresses.
  - Added database-backed current-user lookup and admin authorization.
  - Hardened production JWT secret validation.
  - Verified the authentication test suite: 47 tests passed at the Phase 4 checkpoint.

- **Commit Reference:**
  `c91364b67ba519e2ed2558b2be7ed91d39069cad` — Phase 4 authentication and authorization implementation. Committed locally; not yet pushed.

---

### Entry 7: 2026-11-28 — Phase 5: Public Events and Ticket Availability API

- **Objective:** Allow users to browse published events and inspect ticket availability without exposing internal inventory counters.

- **Prompt Summary:**
  Implement public event listing and event detail endpoints with pagination, deterministic ordering, published-event filtering, and response schemas that calculate available ticket quantities from capacity, held, and sold values.

- **AI/Tool Output:**
  Added event response schemas and public API routes for listing published events and retrieving an individual published event. Registered the events router in the FastAPI application.

- **What Was Incomplete, Incorrect, or Needed Improvement:**
  1. Internal fields such as `capacity`, `held`, and `sold` should not be exposed directly in public responses.
  2. Availability should be calculated consistently as `capacity - held - sold`.
  3. Draft events should not be visible through public endpoints.
  4. Event listing needed deterministic ordering when multiple events have the same start time.

- **Developer Review & Actions:**
  - Added computed `available_quantity` and `is_available` response fields.
  - Excluded internal inventory counters from public ticket responses.
  - Restricted public endpoints to published events.
  - Added pagination and deterministic ordering by event start time and event ID.
  - Verified the complete backend test suite: 61 tests passed at the Phase 5 checkpoint.

- **Commit Reference:**
  `a53ecb6` — `feat(events): add public event and availability APIs`. Committed locally; not yet pushed.

---

### Entry 8: 2026-11-28 — Phase 6: Organizer Role, Event Ownership Foundation, and Admin Promotion

- **Objective:** Establish the organizer role, associate events with their organizers, and provide a protected administrative workflow for promoting customer accounts.

- **Prompt Summary:**
  Extend the user role model and PostgreSQL schema to support organizers. Add nullable event ownership for existing seeded events, implement server-side organizer authorization, create a secure first-admin bootstrap script, and add an admin-only customer promotion endpoint with audit logging.

- **AI/Tool Output:**
  Added an Alembic migration for the organizer role and nullable `events.organizer_id` foreign key. Updated SQLAlchemy relationships and authorization dependencies. Implemented an admin promotion endpoint and a first-admin bootstrap script.

- **What Was Incomplete, Incorrect, or Needed Improvement:**
  1. The existing database role constraint initially allowed only customer and admin roles; the migration needed to add organizer without losing existing users.
  2. Existing seeded events needed to remain valid with nullable organizer ownership.
  3. Organizer access needed to be checked server-side, with admin access also permitted where appropriate.
  4. Administrative role changes needed an audit record in the same database transaction.
  5. The bootstrap script's original email validation only checked for an `@` character and was subsequently improved to use Pydantic `EmailStr` validation.

- **Developer Review & Actions:**
  - Created migration `6fc6c0b7b1e1` and applied it successfully.
  - Verified the database role constraint, nullable organizer foreign key, and `RESTRICT` deletion behavior.
  - Confirmed existing seeded events remained intact and unassigned.
  - Added `require_organizer`, permitting organizer and admin roles.
  - Added an admin-only customer promotion endpoint with row locking, role checks, and audit logging.
  - Created a bootstrap script using a PostgreSQL advisory transaction lock to prevent concurrent first-admin creation.
  - Added six admin endpoint tests covering successful promotion, audit logging, unauthorized roles, missing users, and invalid role transitions.
  - Verified the full backend suite at the Phase 6 checkpoint: 67 tests passed.
  - After the subsequent test-helper and bootstrap email-validation cleanup, verified both Python files compile and all six admin tests pass.
  - Verified `alembic check` reported no new upgrade operations after the migration was applied.

- **Current Status:**
  Phase 6 implementation is complete and committed locally.

- **Commit Reference:**
  `938753f` — `feat(admin): add organizer role and promotion`. Committed locally; not yet pushed.

---

### Entry 9: 2026-11-28 — Phase 7: Organizer Event Creation and Atomic Ticket Tier Initialization

- **Objective:** Allow authorized organizers and administrators to create draft events with an initial ticket tier in a single database transaction.

- **Prompt Summary:**
  Implement `POST /events` using FastAPI, SQLAlchemy, and Pydantic v2. Require organizer or admin authorization, assign event ownership from the authenticated user, prevent clients from controlling internal fields, initialize ticket inventory safely, validate event dates and ticket values, and ensure event and ticket-tier creation are atomic.

- **AI/Tool Output:**
  Added the event creation endpoint to `backend/app/api/events.py` and request schemas to `backend/app/schemas/events.py`. Added `backend/tests/test_event_creation.py` to verify authorization, validation, ownership, inventory initialization, and transaction rollback.

- **What Was Incomplete, Incorrect, or Needed Improvement:**
  1. Ticket price and capacity needed strict integer validation to reject booleans and floats.
  2. Unexpected request fields needed to be rejected, including attempts to provide `organizer_id`, `status`, `held`, or `sold`.
  3. Event ownership needed to come from the authenticated user rather than client input.
  4. Newly created events must always start as drafts.
  5. Event and initial ticket-tier creation must be atomic.
  6. Event start times must be timezone-aware and in the future.

- **Developer Review & Actions:**
  - Implemented `POST /events` with organizer/admin authorization.
  - Assigned `organizer_id` from the authenticated user's database record.
  - Explicitly set new event status to `draft`.
  - Created the event and initial ticket tier in one transaction using `flush()` and a single commit.
  - Initialized `held` and `sold` to zero.
  - Added rollback handling for transaction failures.
  - Preserved the existing public event listing and detail endpoints.
  - Added strict integer validation for `price_paise` and `capacity`.
  - Added validation for event dates, required fields, string lengths, and unexpected request fields.
  - Added tests for organizer/admin access, customer and unauthenticated access rejection, server-controlled fields, invalid dates, invalid ticket values, and empty event titles.
  - Added a simulated commit-failure test verifying that the event is not persisted when ticket-tier creation fails.
  - Verified the event creation test suite: 19 passed.
  - Verified the complete backend test suite: 86 passed, 0 failed.
  - `git diff --check` completed without errors.
  - One non-blocking Starlette/AnyIO deprecation warning remained.

- **Current Status:**
  Phase 7 implementation, tests, and Git review are complete. Committed locally; not pushed.

- **Commit Reference:**
  `b10a39f` — `feat(events): add organizer event creation`. Committed locally; not pushed.

---

### Entry 10: 2026-11-29 — Phase 8A: Atomic Ticket Hold Creation

- **Objective:** Implement `POST /holds` to reserve ticket inventory safely using a PostgreSQL conditional update, with hold creation and audit logging in the same transaction.

- **Prompt Summary:**
  Provided the existing Phase 0–7 architecture, database models, inventory reconciliation formula, authorization rules, HTTP error expectations, five-minute database-time expiry requirement, and concurrency test scenarios. Restricted this phase to hold creation only.

- **AI/Tool Output:**
  Created `backend/app/api/holds.py`, `backend/app/schemas/holds.py`, and `backend/tests/test_holds.py`.

- **Concurrency Design (G1):**
  Used a single conditional PostgreSQL `UPDATE` on `ticket_types`, requiring:
  - The requested ticket tier to exist.
  - Its associated event to be published.
  - `held + sold + requested_quantity <= capacity`.

  The update increments `held` and uses `RETURNING` to determine whether the reservation succeeded. No read-then-update reservation or application-level mutex is used. PostgreSQL row locking and predicate re-evaluation protect against concurrent overselling.

- **Transaction and Authorization:**
  - Only authenticated customers can create holds.
  - The user ID is taken from the authenticated database user, not request input.
  - Hold expiry is calculated using PostgreSQL `now() + interval '5 minutes'`.
  - Inventory increment, hold insertion, and `hold.created` audit record are committed in one transaction.
  - Failures roll back the transaction.
  - Missing or unpublished ticket tiers return 404; insufficient inventory returns 409.

- **What Was Incomplete, Incorrect, or Needed Improvement:**
  1. The supplied ZIP did not include the `main.py` router registration change, so the holds router had to be registered manually.
  2. During manual integration, the admin router was briefly registered twice. This was corrected before testing.
  3. No application-code correction was required after the focused and complete test suites passed.

- **Developer Review & Actions:**
  - Reviewed the supplied hold schema, endpoint, and tests before copying them into the project.
  - Added the three files and registered `holds_router` in `backend/app/main.py`.
  - Verified Python syntax using `py_compile`.
  - Ran the focused hold test suite: **22 passed**.
  - Ran the complete backend test suite: **108 passed, 0 failed**.
  - The concurrency test passed, verifying successful reservations did not exceed available capacity and that the final held inventory matched active holds.
  - Verified rollback behavior and audit logging through the tests.
  - One non-blocking Starlette/AnyIO deprecation warning remained.

- **Current Status:**
  Phase 8A implementation and tests are complete locally. Only hold creation is implemented in this phase. Hold release/expiry processing, confirmation, cancellation, and idempotency workflows remain pending.

- **Commit Reference:**
  Pending developer review and explicit commit approval. Not pushed.
## 2026-11-29 - Phase 8B: hold release and automatic expiry

**Goal:** `DELETE /holds/{hold_id}` plus a background expiry worker; inventory restored exactly once even when release and expiry race.

**Implementation**
- Added `backend/app/hold_lifecycle.py` for manual release and bounded expiry batches.
- Added `backend/app/api/hold_release.py` and `backend/app/schemas/hold_lifecycle.py` for the customer release API.
- Added `backend/app/expiry_worker.py`; FastAPI lifespan starts and stops the periodic worker, and synchronous database work runs in a worker thread.
- Integrated the release router and expiry lifespan in `backend/app/main.py`.
- Connected `settings.HOLD_TTL_SECONDS` to PostgreSQL hold expiry calculation in `backend/app/api/holds.py`.
- Lock order: holds rows first, then ticket type rows in sorted order. Phase 9 confirmation must follow the same order.
- Expiry batches use `FOR UPDATE SKIP LOCKED`. Inventory restoration is guarded by `held >= qty`; hold transition, inventory update and audit insertion share one transaction.
- Manual release reads PostgreSQL `clock_timestamp()` after acquiring the hold row lock so time spent waiting for the lock cannot make the expiry decision stale.
- `SWEEP_INTERVAL_SECONDS` must be finite and positive. `expire_due_holds` accepts integer batch sizes from 1 through 1000 only.
- Automatic expiry writes `hold.expired` with `actor_id=NULL`; manual release writes `hold.released` with the customer actor.

**API behavior**
- Missing or another customer's hold: 404.
- Confirmed hold: 409.
- Active and unexpired hold: released, inventory restored.
- Active but overdue hold: expired, inventory restored, API returns 409.
- Already released hold: idempotent 200; no second inventory decrement.

**Limitations**
- The worker runs inside the API process. It does not run during application downtime. Holds that expire during downtime are processed on the first sweep after restart; inventory remains held until then.
- A Python worker thread cannot be forcibly terminated. Shutdown requests a stop between batches and waits up to 15 seconds. An in-flight batch completes or rolls back atomically.

**Verification status**
- Focused hold lifecycle tests: **34 passed**.
- Full backend test suite at the 2026-11-29 verification checkpoint: **142 passed, 0 failed**.
- One non-blocking Starlette/AnyIO deprecation warning remained.
- These are historical verification results recorded after testing in the project environment. They do not claim that the suite was rerun during this documentation update.

**Commit Reference**
- `150476e` - `feat: hold release and automatic TTL expiry sweeper`.
- This commit includes the release API, lifecycle service, expiry worker, schemas, and lifecycle tests.
---

# AI-Assisted Development Log: 2026-12-01 to 2026-12-02

The following entries document the subsequent implementation and project work. They summarize the development tasks and outcomes; they are not intended to be verbatim copies of individual AI prompts.

## 2026-12-01 - Booking confirmation, cancellation, and booking history

**Goal:** Complete the customer booking lifecycle after ticket holds are created.

**Implementation**
- Added booking confirmation and customer booking-account API modules.
- Implemented idempotent confirmation using a user-scoped idempotency key.
- Added request consistency handling so reusing a key with different request parameters is rejected.
- Added booking history and cancellation schemas and endpoints.
- Added automated tests covering booking behavior, idempotency, ownership, and cancellation.

**Commit Reference**
- `4fc424b` - `feat: idempotent booking confirmation, cancellation and booking history`.

## 2026-12-01 - Payment order and verification integration

**Goal:** Add a payment integration layer without treating an order creation request as proof of payment.

**Implementation**
- Added payment persistence models and database migrations.
- Added payment order creation and payment verification API modules.
- Added a Razorpay client service and payment verification service.
- Added configuration settings and automated tests for payment orders, verification, and client behavior.
- Registered the payment and booking-related routers in the FastAPI application.

**Important limitation**
- Payment order creation and verification code being present does not mean live payments are enabled.
- The project configuration checkpoint used `PAYMENTS_ENABLED=False`. Do not describe the application as processing live payments unless that configuration and the deployed payment flow have subsequently been verified.

**Commit References**
- `74a0741` - `feat: organizer accounts and event approval workflow` (also contains the payment integration files).
- `21128a8` - `chore: register new routers and expiry lifespan`.

## 2026-12-01 - React frontend and customer/organizer workflows

**Goal:** Provide a usable web interface for customers and event organizers.

**Implementation**
- Added the React, TypeScript, and Vite frontend.
- Added authentication and registration screens.
- Added event browsing and the booking interface.
- Added hold countdown and booking interaction components.
- Added customer booking history and an organizer portal.
- Added the Spotly logo component and frontend branding styles.

**Commit Reference**
- `680ba31` - `feat: React frontend with booking, My Bookings and organizer portal`.

## 2026-12-01 - Frontend navigation and visual redesign checkpoint

**Goal:** Refine the frontend layout and navigation while retaining the existing application workflows.

**Implementation**
- Updated the main application layout and navigation.
- Refined authentication, booking, and booking-history screens.
- Updated frontend entry-point integration.
- Included the event-category migration adjustment.

**Commit Reference**
- `1412fbf` - `checkpoint: sonic editorial frontend and navigation`.

## 2026-12-01 - Organizer applications and admin event moderation

**Goal:** Introduce a controlled organizer onboarding and event approval workflow.

**Implementation**
- Added organizer application persistence and schemas.
- Added organizer application submission and review APIs.
- Extended the admin API for organizer and event moderation actions.
- Updated user roles and authentication-related behavior.
- Extended event creation and publication behavior to support moderation.
- Added the event moderation workspace to the frontend.
- Added ticket PDF generation support.
- Added automated tests for organizer applications and event moderation.

**Workflow**
- Organizer applications and event submissions are subject to the configured review process.
- Do not describe an event as publicly available merely because an organizer created it; its moderation/publication state matters.

**Commit References**
- `74a0741` - organizer account and approval workflow foundation.
- `6b7ff06` - `Complete organizer approval and event moderation workflow`.

## 2026-12-01 - Event catalogue and frontend expansion

**Goal:** Expand event discovery and improve the browsing experience.

**Implementation**
- Added event category support.
- Expanded the seeded demo event catalogue to 49+ events.
- Updated the frontend event discovery experience and visual presentation.
- Continued the Sonic Editorial interface direction.

**Commit Reference**
- `3dcccd5` - `feat(events): add event categories, 49+ seeded demo events, and Sonic Editorial UI`.

## 2026-12-02 - Seed validation and registration corrections

**Goal:** Fix issues found during application integration and testing.

**Implementation**
- Added seed-event category validation and corresponding tests.
- Corrected the customer registration payload in the frontend.

**Commit References**
- `06237c8` - `Fix seed event category validation`.
- `131d3f9` - `Fix customer registration payload`.

## 2026-12-02 - Deployment-related commits and Spotly branding

**Goal:** Complete deployment-related repository updates and make the browser tab reflect the Spotly identity.

**Implementation**
- Added the Spotly brand logo to the browser favicon.
- Created deployment-trigger commits for the frontend hosting workflow.
- These commits document deployment-related actions; they should not be treated as independent proof that every production feature was tested end to end.

**Commit References**
- `10bed9a` - `Trigger Vercel production deployment`.
- `73760fc` - `Trigger deployment with verified Git author`.
- `02c7c68` - `Update browser favicon with Spotly brand logo`.

## 2026-12-02 - README and application screenshots

**Goal:** Make the repository easier to evaluate, understand, and run.

**Implementation**
- Expanded the root README with project information and setup/deployment documentation.
- Added application screenshots:
  - `docs/screenshots/spotly-homepage.jpeg`
  - `docs/screenshots/spotly-events.jpeg`
- Included the screenshots in the repository documentation.

**Commit Reference**
- `e038861` - `Improve project README and add application screenshots`.

## Documentation and verification rules

- Commit references above identify the recorded implementation history.
- A commit containing tests does not, by itself, prove those tests passed.
- Preserve exact test results and dates when documenting verification.
- Keep mock or disabled payment behavior distinct from live payment processing.
- Keep local development, deployed availability, and production end-to-end verification as separate claims.
- Do not record credentials, API secrets, database connection strings, or private tokens in this file.
