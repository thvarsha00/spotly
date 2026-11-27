# Spotly

> **Find your event. Claim your spot.**

Spotly is an event ticket reservation system designed to handle high-concurrency ticket sales with guaranteed correctness. It prevents overselling during high-concurrency requests, reclaims abandoned holds automatically, guarantees idempotency on duplicate reservation requests, and enforces strict authorization.

**Developer:** Varsha Vanganuru

**Context:** Snovasys Fresher Hiring Challenge 2026

---

## Technology Stack

- **Backend:** Python 3.10+, FastAPI
- **Database:** PostgreSQL (single source of truth)
- **ORM & Migrations:** SQLAlchemy 2, Alembic
- **Validation:** Pydantic v2
- **Authentication:** JWT (Customer & Admin roles)
- **Frontend:** React + Vite
- **Testing:** pytest, httpx
- **CI:** GitHub Actions

---

## Architectural Principles

1. **PostgreSQL as Source of Truth:** No secondary caches or dual-write databases (no SQLite, no Redis).
2. **Atomic Inventory Control:** Ticket counters (`capacity`, `held`, `sold`) are managed via atomic database operations to prevent overselling under high concurrency.
3. **Lazy Release & Background Sweeper:** 5-minute temporary holds expire cleanly based on database server time.
4. **Strict Idempotency:** Dedicated database table tracking `(user_id, key)` unique constraints prevents duplicate bookings from retries.
5. **Exact Money Handling:** All currency values are stored as integer paise.
6. **Explicit Scope Boundaries:** Payments, refunds, organizer roles, emails, and named seat maps are strictly out of scope.

---

## Project Status & Roadmap

- [x] **Phase 0: Project Foundation**
- [ ] **Phase 1: Database, SQLAlchemy Models, Alembic, Authentication, Roles, Seed Data and Deployment Skeleton**
- [ ] **Phase 2: Events, Ticket Types and Atomic Holds**
- [ ] **Phase 3: Expiry, Release and Background Sweeper**
- [ ] **Phase 4: Confirmation, Idempotency, Ownership and Cancellation**
- [ ] **Phase 5: Audit Logs, Reconciliation and Admin**
- [ ] **Phase 6: React Frontend**
- [ ] **Phase 7: Tests, CI, Deployment and Hardening**
- [ ] **Phase 8: Documentation and Submission**

---

## Getting Started (Local Development)

### Prerequisites

- Python 3.10+
- Git
- PostgreSQL 16+ (or Docker / Docker Desktop)

### Backend Setup

1. Open PowerShell and navigate to the backend directory:
   ```powershell
   cd backend
   ```
2. Create and activate the Python virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
4. Start the FastAPI development server:
   ```powershell
   uvicorn app.main:app --reload
   ```
5. Check service health:
   Navigate to [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health) or check the OpenAPI docs at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).
