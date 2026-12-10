# PROMPTS.md — SeatSure AI-Assisted Engineering Log

This log documents genuine AI-assisted development interactions during the construction of **SeatSure** on **2026-12-04**, including mistakes caught during execution, technical corrections applied, and verification status.

> **Commit Reference Note:** Initial full-stack implementation landed in local commit `c2fbf78` (`c2fbf78315a31cd06e75ff00c97f84934a57e270`, `"Build SeatSure event booking system"`). Remote GitHub URL will be added once pushed to a private remote.

---

## Entry 1 — Workspace Inspection & Repository Isolation (Stage 1)
- **Date:** 2026-12-04
- **Prompt Summary:** Inspect `c:\Users\vyshu\OneDrive\Desktop\SeatSure` and create the modular React + FastAPI project structure with `.gitignore` and `.env.example`.
- **AI Approach:** Inspected directory contents, runtime versions (`node`, `npm`, `git`, `python`, `psql`), and `git status`.
- **What Was Wrong or Incomplete:**
  - `git status` walked upward and detected an unrelated parent Git repository in `C:\Users\vyshu\.git`, risking accidental tracking of user home directory files.
  - The default `python` command pointed to an inaccessible WindowsApps store alias rather than Python 3.13.
- **Correction Applied:**
  - Initialized an isolated repository directly inside `SeatSure` (`git init -b main`).
  - Targeted `C:\Users\vyshu\AppData\Local\Programs\Python\Python313\python.exe` explicitly when creating `backend/.venv`.
- **Commit Link:** Local commit `c2fbf78` (`"Build SeatSure event booking system"`)

---

## Entry 2 — PostgreSQL Schema, Secret Hygiene & Locking Strategy (Stage 2)
- **Date:** 2026-12-04
- **Prompt Summary:** Design the PostgreSQL schema (`users`, `events`, `seat_holds`, `bookings`, `idempotency_records`), Alembic migration, and `SELECT FOR UPDATE` concurrency strategy.
- **AI Approach:** Created SQLAlchemy 2.0 ORM models, `0001_initial_schema.py`, and `Settings` in `backend/app/core/config.py`, then validated DDL generation via `alembic upgrade head --sql`.
- **What Was Wrong or Incomplete:**
  - The initial draft of `Settings` set a string default (`"dev-only-override-in-env"`) on `jwt_secret_key`, which violated the rule against hardcoded secrets and would have allowed JWT signing without an explicit secret in `.env`.
- **Correction Applied:**
  - Removed the hardcoded string default (`jwt_secret_key: str | None = Field(default=None)`) and added `Settings.require_jwt_secret()` to enforce a configured secret at runtime while still allowing offline `alembic` metadata inspection without secrets.
- **Commit Link:** Local commit `c2fbf78` (`"Build SeatSure event booking system"`)

---

## Entry 3 — Concurrency Locking, Idempotency & SQLAlchemy Transaction Boundary (Stage 3)
- **Date:** 2026-12-04
- **Prompt Summary:** Implement FastAPI authentication, transactional hold/confirm/cancel endpoints, background expiry worker, and separated unit vs. PostgreSQL integration tests.
- **AI Approach:** Built `backend/app/services/inventory.py` using canonical `Event -> SeatHold -> Booking` row locking (`SELECT ... FOR UPDATE`), SHA-256 `request_hash` verification, and dual lazy + worker hold expiry.
- **What Was Wrong or Incomplete:**
  - In `confirm_hold()`, an early-return path after acquiring `Event` lock and finding an already-committed `IdempotencyRecord` called `db.rollback()`, which could expire attributes on the returned `Booking` ORM object before serialization; additionally `hold_meta.event_id` was referenced across the lock boundary.
  - All 6 `@pytest.mark.postgres` concurrency tests were skipped during Stage 3 because PostgreSQL was not yet installed on the machine.
- **Correction Applied:**
  - Extracted `hold_event_id` as a plain `UUID` before acquiring locks and replaced `db.rollback()` on the idempotent replay branch with `db.commit()` (paired with `expire_on_commit=False`) to release the `Event` lock cleanly without invalidating `Booking` attributes.
  - Kept `@pytest.mark.unit` (`16 passed`) strictly separated from `@pytest.mark.postgres` in `pytest.ini` rather than substituting SQLite.
- **Commit Link:** Local commit `c2fbf78` (`"Build SeatSure event booking system"`)

---

## Entry 4 — Frontend TypeScript Isolation & Error Type Narrowing (Stage 4)
- **Date:** 2026-12-04
- **Prompt Summary:** Implement the React + Vite + TypeScript + Tailwind CSS pages (auth, live events, seat hold countdown, idempotent confirmation, My Bookings, Organiser Dashboard) and verify `npm run build`.
- **AI Approach:** Created `tsconfig.app.json`, `tsconfig.node.json`, `src/api/client.ts`, `AuthContext`, `CountdownTimer` (using `server_time` clock offset), and all 6 routes.
- **What Was Wrong or Incomplete:**
  - Running `tsc -b && vite build` failed with `TS2688` because TypeScript discovered unrelated `@types/*` directories in an ancestor `node_modules` folder above the project workspace.
  - Intersecting `ApiErrorBody & { detail?: string | Array<{ msg?: string }> }` in `src/api/client.ts` narrowed FastAPI validation array elements to `never` (`TS2339`).
- **Correction Applied:**
  - Restricted `tsconfig.app.json` (`"types": ["vite/client"]`) and `tsconfig.node.json` (`"types": []`), and replaced the intersected error payload type with a clean union `{ detail?: string | Array<{ msg?: string }>; error_code?: string }`.
  - Re-ran `npm run typecheck` and `npm run build`, both passing with exit code `0`.
- **Commit Link:** Local commit `c2fbf78` (`"Build SeatSure event booking system"`)

---

## Entry 5 — Real PostgreSQL Migrations, Concurrency Verification & `/health` Check (Stage 5)
- **Date:** 2026-12-04
- **Prompt Summary:** Verify `.env` and `.gitignore`, run Alembic migrations against `seatsure`, run all unit and all 6 PostgreSQL concurrency/integration tests with `REQUIRE_POSTGRES=1`, and verify `GET /health`.
- **AI Approach:** Checked PostgreSQL 17 service (`postgresql-x64-17`) and `.env` configuration, then ran `alembic upgrade head`, `pytest`, and a `uvicorn` + `httpx` `/health` check.
- **What Was Wrong or Incomplete:**
  - Initially, `.env` contained raw lines without `KEY=VALUE` variable names, blocking PostgreSQL connection.
  - Once `.env` was fixed, `backend/tests/conftest.py` read `os.getenv("TEST_DATABASE_URL", default)` instead of `get_settings().test_database_url`, meaning Pytest would ignore `TEST_DATABASE_URL` defined only in root `.env`.
  - `Invoke-WebRequest` failed in the non-interactive console and `httpx` hit the outbound proxy on `127.0.0.1` until `trust_env=False` was used.
- **Correction Applied:**
  - Updated `pg_engine` in `backend/tests/conftest.py` to resolve `os.getenv("TEST_DATABASE_URL") or get_settings().test_database_url` and assert a `postgresql` scheme.
  - Applied `alembic upgrade head` (`0001_initial_schema (head)`), passed all `22` tests (`16` unit + `6` real PostgreSQL concurrency/idempotency/ownership/expiry/reconciliation tests with `REQUIRE_POSTGRES=1`), and verified `GET /health` returned `200 OK` (`{"status":"ok","database":"connected"}`).
- **Commit Link:** Local commit `c2fbf78` (`"Build SeatSure event booking system"`)

---

---

## Entry 6 — Final Regression Testing & Live Deployment Verification

- **Date:** 2026-12-10
- **Prompt Summary:** Run the complete unit and PostgreSQL integration test suites and verify the deployed SeatSure application.
- **AI Approach:** Executed separate unit tests, PostgreSQL integration tests, and the complete pytest suite.
- **Verification Results:**
  - Unit tests: 79 passed.
  - PostgreSQL integration tests: 30 passed.
  - Full test suite: 109 passed, 0 failed.
  - Concurrent booking, idempotency, hold expiry, authorization, cancellation, and inventory reconciliation tests passed.
  - Live frontend: registration/login, event listing, seat hold countdown, booking confirmation, and booking history verified successfully.
- **Remaining Verification:** Complete live cancellation and hold-expiry checks.
- **Deployment:** https://seat-sure-six.vercel.app/
- **Repository:** https://github.com/madhunani-2104/SeatSure
