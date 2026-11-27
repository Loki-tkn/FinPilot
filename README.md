# FinPilot – AI Personal Finance & Smart Purchasing Assistant

A full-stack Vietnamese personal-finance assistant: cash-flow tracking, savings goals,
product scanning, a BUY / WAIT / AVOID purchase coach, and an AI coach backed by Gemini.

- **Frontend:** Next.js 14 (App Router), TypeScript, Tailwind CSS, Radix/shadcn-style
  components, Lucide, Recharts.
- **Backend:** FastAPI, SQLAlchemy 2.0, PostgreSQL (SQLite supported for local/tests),
  Alembic, Pydantic v2, JWT (PyJWT), bcrypt, Gemini API.

The frontend works in two modes:

| Mode | How | Data |
| --- | --- | --- |
| Mock (default) | `NEXT_PUBLIC_API_BASE_URL` empty | Versioned demo DB in `localStorage` |
| API | `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api` | FastAPI + PostgreSQL, JWT auth |

Both modes use the same TypeScript contracts, so no UI code changes are needed to switch.

## Quick start

### 1. Mock mode (no backend)

Requirements: Node.js 18.17+ or Bun.

```bash
bun install
bun run dev
```

Open http://localhost:3000 and sign in with the demo account.

### 2. Full stack

Requirements: Python 3.11+ and PostgreSQL 14+ (SQLite is fine for a first run).

```bash
# ── Backend ────────────────────────────────────────────────────────────────
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt

cp .env.example .env          # then edit DATABASE_URL and JWT_SECRET
# PostgreSQL: createdb finpilot

python -m alembic upgrade head
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/health

```bash
# ── Frontend (new terminal, repo root) ─────────────────────────────────────
# Create .env.local in the repo root with:
# NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api
bun run dev
```

> **Windows/PowerShell:** `VAR=value bun run dev` is bash syntax and fails in PowerShell.
> Either use `.env.local` as above, or set the variable for the current window:
>
> ```powershell
> $env:NEXT_PUBLIC_API_BASE_URL = "http://127.0.0.1:8000/api"
> bun run dev
> ```

`NEXT_PUBLIC_*` variables are inlined by Next.js: restart the dev server after changing the
URL, and set it for the production build too.

> This workspace includes `backend/.env` set to SQLite (`backend/finpilot.db`) because no
> PostgreSQL server is installed on this machine. Use `backend/.env.example` and a
> PostgreSQL `DATABASE_URL` for production.

## Demo account

- Email: `demo@finpilot.vn`
- Password: `finpilot2026`

The login page has a one-click demo button. In API mode the account is seeded on startup with
66 transactions, 5 goals and an `84.500.000 ₫` balance, matching mock mode. Registration
creates an empty wallet for the new account.

## Scripts

| Command | Description |
| --- | --- |
| `bun run dev` | Next.js dev server |
| `bun run build` | Production build (static export) |
| `bun run build:compile` | Compile-only build – use this on Windows + OneDrive |
| `bun run start` | Serve the production build |
| `bun run typecheck` | `tsc --noEmit` |
| `cd backend && python -m pytest -q` | Backend test suite (44 tests) |
| `cd backend && python -m alembic upgrade head` | Apply migrations |
| `cd backend && python -m uvicorn app.main:app --reload --port 8000` | API dev server |

## Routes

| Route | Description |
| --- | --- |
| `/` | Marketing landing page with a data-driven preview |
| `/login`, `/register` | Auth (JWT in API mode, local session in mock mode) |
| `/dashboard` | Balance, income, expenses, 6-month cash flow, category donut, recent activity, goals, insights |
| `/dashboard/transactions` | Search/filter, add/edit/delete, CSV import, summary totals |
| `/dashboard/goals` | Goals CRUD, contributions, projections |
| `/dashboard/scanner` | Image upload + manual input → product extraction |
| `/dashboard/purchase` | BUY / WAIT / AVOID / INSUFFICIENT_DATA, affordability, goal impact, 6-month simulation, confirmed purchase recording |
| `/dashboard/coach` | Gemini chat with conversation history and finance tools |
| `/dashboard/settings` | Profile, safety buffer, savings target, notifications, demo reset |

## Project structure

```
app/                          Next.js routes (landing, auth, dashboard)
components/                   UI primitives, layout, dashboard/transactions/goals/purchase
mocks/                        All mock datasets + localStorage demo store
services/                     Data layer: mock now, HTTP when NEXT_PUBLIC_API_BASE_URL is set
lib/                          Formatting, derived finance math, purchase engine, insights
types/                        Shared TypeScript contracts

backend/
  app/
    core/                     config, security (bcrypt/JWT), errors, rate limit, Gemini client
    db/                       engine/session, declarative base, seed data + seeding
    models/                   users, financial profiles, transactions, categories, goals,
                              products, scans, purchase analyses, chat sessions/messages
    schemas/                  Pydantic v2 request/response models (camelCase aliases)
    api/                      deps + routes: auth, finance, transactions, goals, profile,
                              products, scanner, purchase, coach
    services/
      finance/                calculations (KPIs, cash flow, summaries) + serializers
      goals/                  CRUD, contributions, projections
      purchase/               pure decision engine + analysis/record service
      vision/                 Gemini vision provider + heuristic fallback + scan service
      ai/                     Gemini provider loop, finance tools, fallback coach, sessions
    main.py                   FastAPI app, CORS, error handlers, startup seeding
  alembic/                    Migration environment + initial schema
  tests/                      pytest suite (auth, CRUD, finance, goals, purchase, AI, isolation)
  requirements.txt
  .env.example
```

## API and database

- **[API_CONTRACT.md](API_CONTRACT.md)** – every endpoint, payload, error code, confirmation
  rule and the frontend ↔ endpoint map.
- **[DATABASE.md](DATABASE.md)** – tables, indexes, ownership rules, migrations and seeding.
- **[TEAM_TASKS.md](TEAM_TASKS.md)** – ownership split for a three-person team and next steps.

### Security model (MVP)

- Passwords hashed with bcrypt (cost 12); JWTs signed HS256 with a server-only secret.
- Every query is scoped by the authenticated `user_id`; foreign resources return `404`.
- Destructive financial operations require `confirm=true` **after** a UI confirmation dialog.
- CORS restricted to `CORS_ORIGINS`; uploads limited to 8 MB and validated as images/CSV.
- Gemini key, JWT secret and database URL stay in `backend/.env` (git-ignored). The browser
  only ever receives a JWT and its own data.

### AI coach

`POST /coach/sessions` starts a server-stored conversation. Messages go to Gemini with a
system prompt that forbids inventing numbers and a small set of **read-only tools** executed
by the backend (`get_finance_overview`, `get_spending_summary`, `get_cashflow`, `get_goals`,
`get_recent_transactions`, `simulate_purchase`). The model never queries the database.
History is trimmed to the last 16 messages, output is capped, and each user is limited to
`AI_RATE_LIMIT_PER_HOUR` requests per hour (in-process limiter).

Set `GEMINI_API_KEY` in `backend/.env`. Without a key – or if Gemini fails – the coach
answers with a deterministic Vietnamese fallback grounded in the same server-side numbers and
returns `mode: "fallback"`; the UI stays functional. Vision uses the same key for product
extraction and falls back to catalogue keyword matching.

Gemini was **not exercised with a live key** in this workspace (no key configured); request
shape, fallback paths, tool execution and message persistence are covered by tests and a
manual API smoke run.

## Verified

- `cd backend && python -m pytest -q` → **44 passed**
- Alembic `upgrade head` creates all tables on SQLite; PostgreSQL uses the same migration.
- `bun run typecheck` passes.
- `bun run build:compile` passes and `next start` serves `/login`, `/dashboard` and
  `/dashboard/purchase` with HTTP 200. The full `bun run build` fails **only in this
  OneDrive folder** (`EEXIST: mkdir .next/server/app`): OneDrive marks project directories
  read-only and Windows rejects `mkdir(recursive)` on them. This is an environment issue,
  not a code error – use `bun run build:compile`, or move the repo outside OneDrive.
- API smoke (SQLite): demo login, snapshot, overview, paginated transactions, scanner,
  purchase analysis, coach session + fallback reply, CSV import, confirmed purchase record.
- Browser (API mode): demo login → dashboard (server data), purchase page (server analysis),
  confirmed purchase record, coach welcome + reply from the server.

## Limitations / next steps

- No refresh tokens or server-side session revocation yet; JWTs expire after 7 days.
- AI rate limiting is per process; use Redis for multiple workers.
- Uploaded images are not persisted (only the extracted product data).
- Transactions table paginates client-side; the API already supports server pagination.
- Financial results are illustrative and not investment advice.
