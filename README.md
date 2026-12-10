# SeatSure — Smart Event Booking System

> Zero-oversell event ticketing platform built with **React + Vite + TypeScript + Tailwind CSS**, **FastAPI**, **SQLAlchemy 2.0**, **Alembic**, and **PostgreSQL** (`SELECT ... FOR UPDATE`).

---

## 1. Project Overview & Problem Statement

In high-demand event ticketing, naive "check availability in application code, then insert booking" flows fail under concurrency: two users checking out simultaneously can both read `available = 1` and oversell the event. Network retries can also create duplicate charges/bookings, and abandoned checkouts can permanently lock seats.

**SeatSure** solves these problems at the PostgreSQL transaction and schema layer:
- **G1 — No Overselling:** Every inventory-mutating operation acquires a PostgreSQL row-level lock (`SELECT ... FOR UPDATE`) on the target `events` row first, serializing concurrent holds, confirmations, releases, and cancellations.
- **G2 — Automatic Hold Expiry:** Timed holds store UTC `TIMESTAMPTZ` deadlines (`expires_at`), are excluded lazily in live availability queries (`expires_at > now_utc`), and are transitioned to `expired` both lazily inside locked transactions and periodically by an `asyncio` background expiry worker.
- **G3 — Idempotent Confirmation:** Confirming a hold requires an `Idempotency-Key` header backed by `UNIQUE (user_id, idempotency_key)` on `idempotency_records` and `bookings`, plus a canonical SHA-256 `request_hash`. Retrying the same confirmation returns the original booking (`200 OK` replay), while reusing a key for a different hold fails with `409 Conflict`.
- **G4 — Backend Ownership & Role Enforcement:** Every hold confirmation/release and booking cancellation verifies `resource.user_id == current_user.id` on the server. Event creation and management endpoints require `role == "organiser"` and `event.organiser_id == current_user.id`.
- **G5 — Exact Inventory Reconciliation:** Live availability is always derived from persisted database state:
  $$\text{available\_seats} = \text{capacity} - \text{active\_holds} - \text{confirmed\_bookings}$$

---

## 2. Implemented Features

### Backend (FastAPI + PostgreSQL)
- **Authentication:** User registration and login (`attendee` or `organiser` role) with Argon2id password hashing (`pwdlib`) and signed `HS256` JWT access tokens (`PyJWT`).
- **Events & Live Availability:** Organisers can create, update capacity (guarded against dropping below `active_holds + confirmed_bookings`), and cancel events. Authenticated users can browse published events and inspect live reconciled availability.
- **Timed Seat Holds:** Users can reserve `1..N` seats for a configurable TTL (`HOLD_DURATION_SECONDS`, default `120` seconds).
- **Idempotent Booking Confirmation:** Converts an `active` hold into a `confirmed` booking atomically with `Idempotency-Key` protection (`201 Created` initially, `200 OK` on replay).
- **Hold Release & Booking Cancellation:** Users can release active holds (`DELETE /api/v1/holds/{hold_id}`) or cancel confirmed bookings (`POST /api/v1/bookings/{booking_id}/cancel`) and restore availability immediately.
- **Background & Lazy Expiry:** Overdue holds are excluded immediately from inventory and swept to `expired` by the background worker (`run_expiry_worker`) and locked write transactions.

### Frontend (React + Vite + TypeScript + Tailwind CSS)
- **Dark Navy / Violet / Blue UI:** Responsive glassmorphic layout built with Tailwind CSS and Lucide icons.
- **Auth Screens:** `/login` and `/register` (with attendee/organiser role selector) and persistent JWT session restoration via `GET /api/v1/auth/me`.
- **Events Catalog (`/events`):** Searchable event cards with live utilization bars, available/held/confirmed seat counters, and 15-second + manual refresh.
- **Event Detail & Checkout (`/events/:eventId`):** Seat quantity stepper, hold creation, server-clock-synchronized `MM:SS` countdown (`server_time` offset calculation), persisted per-hold `Idempotency-Key`, confirm/release actions, and auto-refresh on expiry.
- **My Bookings (`/bookings`):** Active holds with live countdowns + confirm/release controls, confirmed/cancelled bookings with cancellation support, and hold history.
- **Organiser Dashboard (`/organiser`):** Role-gated route and navbar link to publish events, monitor live capacity/holds/bookings, update capacity safely, and cancel events.

---

## 3. Technology Stack & Architecture

| Layer | Technology |
| :--- | :--- |
| Frontend | React 18, TypeScript, Vite 6, Tailwind CSS 3, React Router 7, Lucide React |
| Backend API | Python 3.13, FastAPI 0.115, Uvicorn, Pydantic v2 |
| Database & ORM | PostgreSQL 17, SQLAlchemy 2.0, Psycopg 3, Alembic 1.14 |
| Auth & Security | PyJWT (`HS256`), `pwdlib[argon2]` (Argon2id) |
| Testing | Pytest (`@pytest.mark.unit` & `@pytest.mark.postgres` concurrency suite) |

### Directory Layout
```text
SeatSure/
├── .env.example
├── .gitignore
├── PROMPTS.md
├── README.md
├── backend/
│   ├── alembic.ini
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── alembic/versions/0001_initial_schema.py
│   ├── app/
│   │   ├── main.py
│   │   ├── core/        # config, database, security, exceptions
│   │   ├── models/      # User, Event, SeatHold, Booking, IdempotencyRecord
│   │   ├── schemas/     # Pydantic request/response contracts
│   │   ├── services/    # transactional inventory locking & expiry worker
│   │   └── api/         # FastAPI dependencies & v1 routes
│   └── tests/
│       ├── conftest.py
│       ├── unit/test_security_and_schemas.py
│       ├── unit/test_service_contracts.py
│       └── integration/test_postgres_booking.py
└── frontend/
    ├── package.json
    ├── vite.config.ts
    └── src/
        ├── api/client.ts
        ├── components/
        ├── context/AuthContext.tsx
        ├── pages/
        ├── types/api.ts
        └── utils/format.ts
```

### Consistent Locking Order
All inventory-changing transactions acquire locks in the same deterministic order to prevent overselling and eliminate deadlocks:
1. `events` (`SELECT ... FOR UPDATE`)
2. `seat_holds` (`SELECT ... FOR UPDATE`)
3. `bookings` (`SELECT ... FOR UPDATE`)
4. `idempotency_records` lookup/insert inside the same atomic commit

---

## 4. PostgreSQL Setup & Configuration

1. **Install PostgreSQL 17 (Windows):**
   ```powershell
   winget install --id PostgreSQL.PostgreSQL.17 -e
   ```
   Ensure the `postgresql-x64-17` service is running on port `5432`.

2. **Create the application and test databases:**
   ```powershell
   & "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -h localhost -c "CREATE USER seatsure WITH PASSWORD 'your_strong_db_password';"
   & "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -h localhost -c "CREATE DATABASE seatsure OWNER seatsure;"
   & "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -h localhost -c "CREATE DATABASE seatsure_test OWNER seatsure;"
   ```

3. **Create the root `.env` file** from [.env.example](file:///c:/Users/vyshu/OneDrive/Desktop/SeatSure/.env.example) (`.env` is ignored by `.gitignore` — never commit secrets):
   ```powershell
   Copy-Item .env.example .env
   ```
   Update `.env` with your PostgreSQL credentials and a strong `JWT_SECRET_KEY` (at least 32 characters; generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`):
   ```env
   DATABASE_URL=postgresql+psycopg://seatsure:your_strong_db_password@localhost:5432/seatsure
   TEST_DATABASE_URL=postgresql+psycopg://seatsure:your_strong_db_password@localhost:5432/seatsure_test
   JWT_SECRET_KEY=replace-with-a-generated-random-secret-at-least-32-chars
   JWT_ALGORITHM=HS256
   ACCESS_TOKEN_EXPIRE_MINUTES=60
   HOLD_DURATION_SECONDS=120
   EXPIRY_WORKER_INTERVAL_SECONDS=15
   CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
   VITE_API_BASE_URL=http://localhost:8000/api/v1
   ```

---

## 5. Backend & Frontend Run Commands

### Backend Setup & Start
```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip.exe install -r requirements.txt
.venv\Scripts\alembic.exe upgrade head
.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```
Health check endpoint: `GET http://127.0.0.1:8000/health` → `{"status":"ok","database":"connected"}`.

### Frontend Setup & Start
```powershell
cd frontend
npm install
npm run dev
```
The Vite dev server runs at `http://localhost:5173` and reads `VITE_API_BASE_URL` from the root `.env`.

### Production Deployment API Configuration

- In Vercel, set `VITE_API_BASE_URL` to `https://seatsure-1.onrender.com/api/v1` for both **Production** and **Preview** environments.
- In Render, set `CORS_ORIGINS` to `https://seat-sure-six.vercel.app`. The backend also permits HTTPS preview hostnames for this Vercel project (`seat-sure-six-*.vercel.app`); other Vercel projects and origins remain blocked.
- Redeploy the Vercel project after changing `VITE_API_BASE_URL`. Vite embeds this value into the static build, so changing the setting alone does not update an already deployed frontend.
- The backend health endpoint is `GET https://seatsure-1.onrender.com/health`; authentication routes are `POST /api/v1/auth/register` and `POST /api/v1/auth/login`.

Production frontend checks:
```powershell
cd frontend
npm run typecheck
npm run build
```

---

## 6. Database Migration & Test Commands

### Alembic Migrations (in `backend/`)
```powershell
.venv\Scripts\alembic.exe upgrade head
.venv\Scripts\alembic.exe current
```

### Pytest Suites (in `backend/`)
- **Unit & service-contract tests only (no DB required):**
  ```powershell
  .venv\Scripts\pytest.exe -v -m unit
  ```
- **Real PostgreSQL integration & concurrency tests (against `TEST_DATABASE_URL`):**
  ```powershell
  $env:REQUIRE_POSTGRES='1'
  .venv\Scripts\pytest.exe -v -m postgres
  ```
- **Full suite (unit + PostgreSQL concurrency/integration):**
  ```powershell
  $env:REQUIRE_POSTGRES='1'
  .venv\Scripts\pytest.exe -v
  ```

---

## 7. API Endpoint Documentation

Base prefix: `/api/v1` (except `/health`). Authenticated routes require `Authorization: Bearer <jwt_token>`.

| Method | Endpoint | Auth / Role | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | Verifies API and PostgreSQL connectivity |
| `POST` | `/api/v1/auth/register` | Public | Registers an `attendee` or `organiser` and returns a JWT |
| `POST` | `/api/v1/auth/login` | Public | Verifies credentials and returns a JWT |
| `GET` | `/api/v1/auth/me` | Authenticated | Returns current user profile |
| `GET` | `/api/v1/events` | Authenticated | Lists published events with live `availability` (`?include_cancelled=true` optional) |
| `GET` | `/api/v1/events/mine` | Organiser | Lists events created by the authenticated organiser |
| `GET` | `/api/v1/events/{event_id}` | Authenticated | Returns event details and live reconciled availability |
| `POST` | `/api/v1/events` | Organiser | Creates a new event with fixed capacity |
| `PATCH` | `/api/v1/events/{event_id}` | Organiser (owner) | Updates event fields/capacity (guarded against committed seats) or cancels event |
| `POST` | `/api/v1/events/{event_id}/holds` | Authenticated | Locks event row and creates a timed `SeatHold` (`seat_count`: `1..50`) |
| `POST` | `/api/v1/holds/{hold_id}/confirm` | Authenticated (owner) | Requires `Idempotency-Key` header; confirms hold into booking (`201` new, `200` replay, `409` key reuse, `410` expired) |
| `DELETE` | `/api/v1/holds/{hold_id}` | Authenticated (owner) | Releases an active hold and restores availability |
| `GET` | `/api/v1/bookings/me` | Authenticated | Returns the caller's holds and bookings with UTC `server_time` |
| `POST` | `/api/v1/bookings/{booking_id}/cancel` | Authenticated (owner) | Cancels a confirmed booking (`409` if already cancelled) and restores availability |

---

## 8. Screenshots

> Screenshots are placeholders until the full-stack local walkthrough and deployment verification in Stage 7 are completed.

- **Events Catalog & Live Availability:** `[Placeholder — docs/screenshots/events-catalog.png]`
- **Event Detail & Live Hold Countdown:** `[Placeholder — docs/screenshots/event-hold-countdown.png]`
- **My Bookings & Cancellation:** `[Placeholder — docs/screenshots/my-bookings.png]`
- **Organiser Dashboard:** `[Placeholder — docs/screenshots/organiser-dashboard.png]`
