# Spotly

<p align="center">
  <strong>Find your event. Claim your spot.</strong>
  <br />
  A full-stack event discovery and ticket reservation platform.
</p>

<p align="center">
  <a href="https://spotly-zs4n.vercel.app/">Live Application</a>
  &nbsp; | &nbsp;
  <a href="https://spotly-spgy.onrender.com/docs">API Documentation</a>
  &nbsp; | &nbsp;
  <a href="https://github.com/thvarsha00/spotly">GitHub Repository</a>
</p>

---

## Overview

Spotly is a full-stack event ticket reservation platform built around reliable inventory management, temporary ticket holds, and controlled booking confirmation.

Users can explore published events, select ticket categories, reserve tickets temporarily, and manage their bookings. Organizers can submit events for review, while administrators handle organizer and event moderation.

The backend uses PostgreSQL as its source of truth and implements transactional inventory operations to protect ticket availability during concurrent booking requests.

**Developer:** Varsha Vanganuru
**Project:** Snovasys Fresher Hiring Challenge 2026

## Live Preview

<p align="center">
  <img src="docs/screenshots/spotly-homepage.jpeg" alt="Spotly homepage" width="48%" />
  <img src="docs/screenshots/spotly-events.jpeg" alt="Spotly event discovery and listings" width="48%" />
</p>

<p align="center">
  <sub>Spotly homepage and event discovery interface</sub>
</p>

**Live application:** https://spotly-zs4n.vercel.app/

## Features

### Event discovery and booking
- Browse published events and their ticket categories.
- View event information and ticket availability.
- Select ticket quantities and create temporary reservations.
- Confirm bookings and access booking information.
- Release a reservation before it expires.
- View and manage booking records.

### Inventory and booking reliability
- Atomic database updates for ticket inventory.
- Temporary ticket holds with a configurable expiry period.
- Automatic release of expired reservations through the hold lifecycle.
- Idempotency protection for booking confirmation requests.
- Ownership checks for booking operations.
- Integer-based currency storage to avoid floating-point money calculations.

### Organizer and administrator workflows
- Customer, organizer, and administrator roles.
- Organizer application and approval workflow.
- Event creation with moderation before publication.
- Draft and published event states.
- Administrative event moderation and management.

### Payment integration
- Backend modules for Razorpay payment orders and payment verification.
- Payment-related operations are separated from booking and inventory logic.
- Payment functionality requires valid Razorpay configuration and credentials.

> Payment provider credentials are not included in this repository. Do not assume that a successful reservation is equivalent to a completed payment.

## Booking Lifecycle

```text
Browse published events
        |
        v
Select ticket category and quantity
        |
        v
Create temporary ticket hold
        |
        v
Inventory is reserved atomically
        |
        v
Confirm booking before hold expiry
        |
        v
Booking confirmation
```

If a hold is released or expires, its reserved inventory becomes available again.

## Core Engineering Principles

| Principle | Implementation |
|---|---|
| No overselling | Atomic PostgreSQL inventory updates |
| Temporary reservations | Configurable hold TTL |
| Expired hold recovery | Hold lifecycle and expiry worker |
| Idempotent confirmation | Unique user and idempotency-key constraint |
| Booking ownership | Authorization checks on booking operations |
| Data consistency | PostgreSQL transactions |
| Money precision | Integer-based currency storage |
| Event moderation | Draft and published event workflow |

The default hold duration is **300 seconds (5 minutes)** and can be configured through `HOLD_TTL_SECONDS`.

## Technology Stack

### Backend
- Python 3.10+
- FastAPI
- SQLAlchemy 2
- Pydantic v2
- Alembic
- PostgreSQL
- JWT authentication
- pytest and HTTPX

### Frontend
- React 19
- TypeScript
- Vite
- Tailwind CSS 4
- Axios
- React Router
- Lucide React

### Infrastructure and tools
- PostgreSQL Docker image
- Neon PostgreSQL for hosted database deployment
- Render for backend hosting
- Vercel for frontend hosting
- Git and GitHub

## Architecture

```text
                  React + Vite
                       |
                       | HTTP / REST
                       v
                  FastAPI Backend
                       |
          +------------+-------------+
          |            |             |
          v            v             v
       Auth API     Events API    Booking APIs
          |            |             |
          v            v             v
       JWT / RBAC   Moderation   Holds / Confirm
          |            |             |
          +------------+-------------+
                       |
                       v
                  PostgreSQL
                       |
             +---------+---------+
             |                   |
             v                   v
        Inventory           Booking Records
        and Holds            and Audit Data
```

PostgreSQL is the authoritative store for ticket inventory and booking state. The frontend communicates with the backend through REST APIs.

## Repository Structure

```text
spotly/
|
|-- backend/
|   |-- app/
|   |   |-- api/          # API route modules
|   |   |-- core/         # Security utilities
|   |   |-- models/       # SQLAlchemy models
|   |   |-- schemas/      # Pydantic schemas
|   |   |-- services/     # Payment and service logic
|   |   |-- main.py       # FastAPI application
|   |   |-- config.py     # Application configuration
|   |   |-- db.py         # Database configuration
|   |   |-- seed.py       # Seed data
|   |   |-- hold_lifecycle.py
|   |   `-- expiry_worker.py
|   |
|   |-- alembic/          # Database migrations
|   |-- tests/            # Backend test suite
|   |-- requirements.txt
|   `-- alembic.ini
|
|-- frontend/
|   |-- public/
|   |-- src/
|   |   |-- assets/
|   |   |-- components/
|   |   `-- utils/
|   |-- package.json
|   `-- vite.config.ts
|
|-- docs/
|   `-- screenshots/
|
|-- docker-compose.yml
|-- .env.example
|-- PROMPTS.md
`-- README.md
```

## Getting Started

### Prerequisites

Install the following before running the project:

- Python 3.10 or later
- Node.js and npm
- Docker Desktop
- Git

### 1. Clone the repository

```powershell
git clone https://github.com/thvarsha00/spotly.git
cd spotly
```

### 2. Configure environment variables

Create a local environment file from the example:

```powershell
Copy-Item .env.example .env
```

Update the values in `.env` for your local environment. In particular, replace the example JWT secret with a secure random value.

The example configuration includes:

| Variable | Purpose |
|---|---|
| `PROJECT_NAME` | Application name |
| `ENVIRONMENT` | Runtime environment |
| `DEBUG` | Debug mode |
| `DATABASE_URL` | PostgreSQL connection string |
| `JWT_SECRET` | JWT signing secret |
| `JWT_ALGORITHM` | JWT signing algorithm |
| `JWT_EXPIRE_MINUTES` | Token expiry |
| `HOLD_TTL_SECONDS` | Temporary reservation duration |
| `MAX_QTY` | Maximum ticket quantity per request |
| `SWEEP_INTERVAL_SECONDS` | Expiry worker interval |
| `CORS_ORIGINS` | Allowed frontend origins |

Never commit `.env`, database passwords, JWT secrets, or payment credentials.

### 3. Start PostgreSQL

From the repository root:

```powershell
docker compose up -d db
```

The supplied Docker Compose configuration exposes PostgreSQL on port `5433` by default.

Check the container:

```powershell
docker compose ps
```

### 4. Set up the backend

Open a new PowerShell terminal:

```powershell
cd backend

python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

Apply database migrations:

```powershell
alembic upgrade head
```

Start the API server:

```powershell
uvicorn app.main:app --reload
```

The backend will be available at:

- API: http://127.0.0.1:8000
- Interactive API documentation: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/health

### 5. Set up the frontend

Open another PowerShell terminal from the repository root:

```powershell
cd frontend
npm install
```

Create a frontend environment file:

```powershell
"VITE_API_BASE_URL=http://127.0.0.1:8000" |
    Set-Content .env.local
```

Start the development server:

```powershell
npm run dev
```

Open the local URL printed by Vite, normally:

http://localhost:5173

## Running Tests

From the backend directory, activate the virtual environment and run:

```powershell
python -m pytest tests -v
```

The backend test suite includes coverage for authentication, event handling, organizer applications, event moderation, ticket holds, booking operations, and payment-related modules.

## Production Deployment

The deployed application uses separate frontend and backend services.

| Component | Platform |
|---|---|
| Frontend | Vercel |
| Backend | Render |
| Database | Neon PostgreSQL |

**Production URLs**

- Frontend: https://spotly-zs4n.vercel.app/
- Backend API: https://spotly-spgy.onrender.com/
- API documentation: https://spotly-spgy.onrender.com/docs

The frontend uses `VITE_API_BASE_URL` to identify the backend API. Production deployments must configure the correct backend URL, database connection, CORS origins, and secure authentication settings.

## Scope and Limitations

- Ticket reservations and inventory management are the primary focus.
- Payment functionality depends on external Razorpay configuration.
- A booking should not be treated as a paid transaction unless payment verification has succeeded.
- Email notifications and named seat-map selection are not part of the documented core workflow.
- Production credentials and secrets must be supplied through deployment environment variables.

## Author

**Varsha Vanganuru**

- GitHub: https://github.com/thvarsha00
- Project repository: https://github.com/thvarsha00/spotly

---

<p align="center">
  <strong>Spotly — Find your event. Claim your spot.</strong>
</p>
