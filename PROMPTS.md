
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

Database constraints and transactional operations are used to protect important business rules.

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
- The initial planned hold duration is five minutes.
- Expired or released holds return inventory.
- Booking confirmation must be idempotent.
- Customers can only manage their own holds and bookings.
- Cancellation returns sold inventory exactly once.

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

---

## 5. Engineering Design: Inventory Concurrency

### 5.1 Atomic inventory reservation

The planned reservation operation uses a conditional PostgreSQL update:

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

A zero-row update indicates unavailable inventory. The application must distinguish missing or unpublished ticket types from sold-out inventory before returning the appropriate response.

### 5.2 Hold expiry and inventory release

The hold lifecycle is designed around guarded state transitions.

A hold can transition from active to:

- Confirmed
- Released
- Expired

Inventory must be returned only when the active state transition succeeds.

Expiry uses the database clock rather than relying on application-server clocks.

A background sweeper will process expired holds in batches using `FOR UPDATE SKIP LOCKED`.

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
- Current database revision: `99dc9056b981`.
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
- Second seed run inserted zero records and skipped existing records.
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
- 47 backend tests passed at the time of the Phase 4 implementation.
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
- Full backend regression suite at that stage: 61 passed.
- Zero test failures.
- One non-blocking Starlette/AnyIO deprecation warning.

Commit: `a53ecb6`

Repository status: Committed locally; not yet pushed to GitHub.

### Phase 6 — Organizer Role and Event Ownership Foundation

**Status: Implemented, tested, and pending final review and commit**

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
- Full backend regression suite: 67 passed, 0 failures.
- One non-blocking Starlette/AnyIO deprecation warning.

Repository status:
- Phase 6 changes are local and uncommitted.
- No Phase 6 commit or push has been made.

---

## 7. Remaining Official Challenge Requirement: Organizer Event Creation

The organizer role and event ownership foundation are implemented.

However, organizer event creation and ownership-enforced event management are not yet complete.

Remaining work:
- Implement organizer-only event creation.
- Associate each newly created event with the authenticated organizer.
- Add server-side ownership checks for event management.
- Allow appropriate admin oversight.
- Add validation tests for event creation.
- Add authorization tests for event ownership.
- Verify that organizers cannot modify or manage events belonging to other organizers.

These features must not be represented as completed until implemented and tested.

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
| Phase 6 | Organizer role, event ownership, admin promotion | Implemented, tested, pending review and commit |
| Phase 7 | Organizer event creation and ownership enforcement | Pending |
| Phase 8 | Atomic ticket holds and inventory protection | Pending |
| Phase 9 | Hold expiry and inventory release | Pending |
| Phase 10 | Idempotent booking confirmation | Pending |
| Phase 11 | Booking cancellation and user booking history | Pending |
| Phase 12 | Audit logs and inventory reconciliation APIs | Pending |
| Phase 13 | React frontend integration | Pending |
| Phase 14 | Deployment and production hardening | Pending |
| Phase 15 | Final testing and challenge submission | Pending |

---

## 9. Testing Strategy

Testing uses PostgreSQL-backed integration tests where database behavior matters.

The test suite covers:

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

Planned critical booking tests include:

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
  - Windows was directing host loopback connections (`127.0.0.1:5432`) to the native Windows PostgreSQL service (where `spotly_user` did not exist) rather than Docker Desktop's port forwarder.
- **Developer Review & Actions:**
  - Evaluated the diagnostic findings and chose to remap the Docker host port rather than disrupting the host machine's native PostgreSQL service.
  - Updated `docker-compose.yml` to bind port `5433:5432`.
  - Updated `DATABASE_URL` default in `app/config.py` and `.env.example` to point to port 5433.
  - Recreated the Docker container and executed `SELECT 1` and `get_db()` against `spotly-postgres`, successfully returning `('spotly_db', 'spotly_user')`.
- **Commit Link:**
  https://github.com/thvarsha00/spotly/commit/8851393b0a76b26c53a3335c5fdd6e739b40cbe0 — *feat(db): add PostgreSQL configuration and SQLAlchemy models*

---

### Entry 3: 2026-11-27 — Phase 1: SQLAlchemy 2.0 Data Models & Inventory Safety Audit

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

### Entry 4: 2026-11-27 — Phase 2: Alembic Migration Foundation & Config Hardening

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

### Entry 5: 2026-11-27 — Phase 3: Seed Data Architecture, Strict Types & Timezone Validation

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
  `c91364b67ba519e2ed2558b2be7ed91d39069cad` — *Phase 4 authentication and authorization implementation*. Committed locally; not yet pushed.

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
  `a53ecb6` — *feat(events): add public event and availability APIs*. Committed locally; not yet pushed.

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
  Phase 6 implementation is complete and committed locally. Phase 7 organizer event creation has been implemented and tested. Booking and hold workflows remain pending.
- **Commit Reference:**
  `938753f` — *feat(admin): add organizer role and promotion*. Committed locally; not yet pushed.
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
  - Verified the event creation test suite: 18 passed.
  - Verified the complete backend test suite: 85 passed, 0 failed.
  - `git diff --check` completed without errors.
  - One non-blocking Starlette/AnyIO deprecation warning remained.

- **Current Status:**
  Phase 7 implementation and tests pass. Final code review and Git review are pending. No Phase 7 commit or push has been performed.

- **Commit Reference:**
  Pending.
