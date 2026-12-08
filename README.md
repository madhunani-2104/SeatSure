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

### Phase 5 — AI Concierge
- **Live Event Discovery:** The authenticated assistant searches published PostgreSQL events and recommends by category, USD budget, and date window; availability and assigned-seat suggestions come from current inventory.
- **FairQueue, Groups & Booking History:** Explains FairQueue and group-booking flows, and retrieves the signed-in user's queue entries, groups, holds, and bookings.
- **Conversation & Fallback:** The assistant carries recent turns for follow-up filters. With `OPENROUTER_API_KEY`, public event-discovery replies can be phrased by the configured OpenRouter model; missing or unavailable OpenRouter uses deterministic rule-based PostgreSQL responses. Private booking, queue, and group assistance always remains rule-based and account-scoped.
- **Safety:** The assistant is read-only. Holds, cancellations, queue offers, and group actions require explicit confirmation through their existing application flows.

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

3. **Create the root `.env` file** from [.env.example](./.env.example) (`.env` is ignored by `.gitignore` — never commit secrets):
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
   ENVIRONMENT=development
   DEMO_SEED_ENABLED=false
   ALLOW_DEMO_SEED_IN_PRODUCTION=false
   AUTO_SEED_DEMO_DATA=false
   SEATSURE_DEMO_PASSWORD=
   CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
   VITE_API_BASE_URL=http://localhost:8000/api/v1
   LLM_PROVIDER=openrouter
   LLM_BASE_URL=https://openrouter.ai/api/v1
   LLM_MODEL=openai/gpt-4o-mini
   OPENROUTER_MODEL=openai/gpt-4o-mini
   # Optional: omit or leave empty to use the rule-based fallback.
   OPENROUTER_API_KEY=
   RATE_LIMIT_LOGIN=5/minute
   RATE_LIMIT_REGISTER=3/minute
   RATE_LIMIT_ASSISTANT=10/minute
   RATE_LIMIT_STORAGE_URI=memory://
   TRUST_PROXY_HEADERS=false
   ```

### Demo Seed Safety

- Demo seeding is disabled by default.
- Development/test seeding requires `DEMO_SEED_ENABLED=true`, `AUTO_SEED_DEMO_DATA=true` only for automatic startup, and `SEATSURE_DEMO_PASSWORD` set to a strong non-default password.
- Production additionally requires `ENVIRONMENT=production`, `ALLOW_DEMO_SEED_IN_PRODUCTION=true`, and the explicit demo settings above.
- `python -m app.seed` will refuse to run unless the explicit settings and strong password pass validation.
- The seeder remains idempotent and non-destructive; it does not truncate or delete existing records.

### API Rate Limiting

- Login is limited to `RATE_LIMIT_LOGIN` per client IP.
- Registration is limited to `RATE_LIMIT_REGISTER` per client IP.
- AI Concierge is limited to `RATE_LIMIT_ASSISTANT` per authenticated bearer token, falling back to client IP for unauthenticated requests.
- Exceeded limits return HTTP `429` with `error_code: RATE_LIMIT_EXCEEDED` and a `Retry-After` header.
- Browser browsing and normal booking routes are not limited.

`RATE_LIMIT_STORAGE_URI=memory://` is suitable for a single application instance. For Render or other multi-instance deployments, configure `redis://...` or `rediss://...` as a shared backend and set the URI in `RATE_LIMIT_STORAGE_URI`. Without shared storage, each instance maintains an independent counter and users can exceed the aggregate intended limit.

Set `TRUST_PROXY_HEADERS=true` only behind a trusted reverse proxy such as Render. It reads `X-Forwarded-For` and `X-Real-IP` for client-IP limits. Leave it `false` for direct exposure or untrusted proxy configurations.

For production multi-instance deployments:

- Set `RATE_LIMIT_STORAGE_URI=rediss://...` (preferred) or `redis://...` to the same private/shared Redis service used by every backend instance.
- Set `TRUST_PROXY_HEADERS=true` only when the application is reachable through a trusted proxy.
- Set `TRUSTED_PROXY_CIDRS` to the proxy network CIDRs allowed to supply forwarded IP headers. Do not use `0.0.0.0/0` or `::/0`.
- Redis connectivity is checked during application startup. If Redis is configured but unavailable, startup fails; the application does not silently switch to memory counters.
- Use `memory://` only for local development and isolated tests.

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
| `POST` | `/api/v1/assistant/query` | Authenticated | Searches live events and assists with seats, FairQueue, groups, and the caller's booking history |

---

## 8. Screenshots

> Screenshots are placeholders until the full-stack local walkthrough and deployment verification in Stage 7 are completed.

- **Events Catalog & Live Availability:** `[Placeholder — docs/screenshots/events-catalog.png]`
- **Event Detail & Live Hold Countdown:** `[Placeholder — docs/screenshots/event-hold-countdown.png]`
- **My Bookings & Cancellation:** `[Placeholder — docs/screenshots/my-bookings.png]`
- **Organiser Dashboard:** `[Placeholder — docs/screenshots/organiser-dashboard.png]`
