# FinPilot Database

PostgreSQL 14+ via SQLAlchemy 2.0 (`Mapped`/`mapped_column`) and Alembic.
SQLite is supported for tests and quick local runs; all column types are portable
(`String`, `BigInteger`, `Date`, `DateTime`, `JSON`, `Float`, `Text`, `Boolean`).

## Connections

```
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/finpilot
# SQLite alternative
DATABASE_URL=sqlite+pysqlite:///./finpilot.db
```

`app/db/session.py` creates a pooled engine (`pool_pre_ping=True`) and a scoped session per
request through the `get_db` dependency. Sessions are closed in a `finally` block; services
commit explicitly per use case.

## Tables

```
users 1─1 financial_profiles
  │
  ├─1─* transactions ──*─1 categories
  ├─1─* goals ──1─* goal_contributions
  ├─1─* product_scans ──0─1 products
  ├─1─* purchase_analyses ──0─1 products
  └─1─* chat_sessions ──1─* chat_messages
```

### `users`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `String(36)` PK | UUID |
| `email` | `String(255)` unique, indexed | lowercase |
| `password_hash` | `String(255)` | bcrypt, cost 12 |
| `name` | `String(120)` | |
| `is_demo` | `Boolean` | demo account flag |
| `last_login_at` | `DateTime(tz)` nullable | |
| `created_at` | `DateTime(tz)` | |

### `financial_profiles`

One row per user (`user_id` unique, `ON DELETE CASCADE`). Holds the wallet:

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `String(36)` PK | |
| `user_id` | `String(36)` FK → users | unique |
| `phone`, `city`, `job_title` | `String` | profile display |
| `monthly_income` | `BigInteger` | VND |
| `current_balance` | `BigInteger` | derived wallet, updated on every financial mutation |
| `plan` | `String(20)` | `Free | Plus | Pro` |
| `joined_at` | `Date` | |
| `settings` | `JSON` | camelCase keys (`safetyBufferMonths`, `savingsTargetPercent`, …) |

Balance rule: `current_balance` changes by `+amount` for income, `−amount` for expense,
`−amount` on goal contributions, `−price` on a recorded purchase. Updates and deletes
reverse the previous signed amount before applying the new one.

### `categories`

Reference table, seeded on startup: 12 rows (`salary`, `freelance`, `investment`, `food`,
`shopping`, `transport`, `bills`, `entertainment`, `health`, `education`, `housing`, `other`)
with label, hex color, Lucide icon name and `kind` (`income|expense`).

### `transactions`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `String(36)` PK | |
| `user_id` | FK → users, cascade | indexed with `date` |
| `title` | `String(200)` | |
| `amount` | `BigInteger` | > 0, VND |
| `type` | `String(10)` | `income | expense` |
| `category_id` | `String(32)` FK → categories | indexed with `user_id` |
| `date` | `Date` | |
| `note`, `merchant` | `Text`, `String(160)` nullable | |
| `created_at` | `DateTime(tz)` | tie-breaker for stable ordering |

Indexes: `ix_transactions_user_date (user_id, date)`,
`ix_transactions_user_category (user_id, category_id)`.

### `goals`

`name`, `target_amount`, `saved_amount`, `deadline`, `category`, `monthly_contribution`,
`color`, `icon`, `note`, timestamps. Index `ix_goals_user_deadline (user_id, deadline)`.

### `goal_contributions` (audit trail)

`goal_id`, `user_id`, `amount`, `balance_after`, `contributed_at`. Written in the same
transaction as the goal/balance update, so contributions are auditable and cannot silently
double-count. Cascades with the user.

### `products`

Seeded catalogue (11 rows). `id` is a business key (`prod-…`), plus `name`, `brand`,
`category`, `category_label`, `price`, `emoji`, `description`, `intent` (`need|want`),
`lifespan_months`. Used by the scanner, purchase engine and coach tools.

### `product_scans`

`user_id`, nullable `product_id`, `source` (`image|manual`), `confidence` (0–1),
`attributes` JSON (label/value pairs shown in the UI), `image_filename`, `provider`
(`gemini|heuristic`), `raw_extraction` JSON. Index on `(user_id, created_at)`.
The image itself is **not** stored; only the extraction is persisted.

### `purchase_analyses`

`user_id`, nullable `product_id`, `product_snapshot` JSON (frozen product at analysis time),
`price`, `decision`, `score`, `assessment` JSON (full reasons/affordability/projection),
`recorded_transaction_id` (nullable FK → transactions, `ON DELETE SET NULL`) and
`recorded_at`. Index on `(user_id, created_at)`. The assessment is stored so a confirmed
purchase always records the price that was evaluated and cannot be re-recorded.

### `chat_sessions` / `chat_messages`

`chat_sessions`: `user_id`, `title` (first user message, truncated), `created_at`,
`updated_at`, index `(user_id, updated_at)`.

`chat_messages`: `session_id` (cascade), `role` (`user|assistant`), `content` (Text),
`suggestions` JSON, `created_at`, index `(session_id, created_at)`.

Conversation history is trimmed to the last `AI_MAX_HISTORY_MESSAGES` messages before being
sent to Gemini; it is never sent to any other third party.

## Ownership and isolation

Every user-owned query filters by `user_id` from the verified JWT (`get_current_user`).
Detail routes (`/transactions/{id}`, `/goals/{id}`, `/purchase/...`, `/coach/sessions/{id}`)
return `404` when the row belongs to another user, so existence is not leaked. Purchase
records and chat sessions always derive the user from the token, never from a client id.

## Migrations

Alembic lives in `backend/alembic/`; the initial migration creates all tables and indexes.

```bash
cd backend
# with DATABASE_URL set in backend/.env
python -m alembic upgrade head
python -m alembic current
python -m alembic downgrade -1        # roll back one revision
python -m alembic revision --autogenerate -m "add table"
```

`alembic/env.py` imports `app.models` so autogenerate sees every table and uses
`settings.database_url` from the environment/.env file. Do not edit the generated revision
manually unless you also keep the models in sync.

## Seeding

`app/db/seed.py` seeds reference data idempotently on FastAPI startup when
`SEED_ON_STARTUP=true`:

1. categories (always, reference data)
2. products (always, reference data)
3. demo user `demo@finpilot.vn` with profile, 66 relative-dated transactions, 5 goals and
   `84.500.000 ₫` balance (only when missing)

The demo dataset mirrors `mocks/` on the frontend so mock mode and API mode display the same
numbers. `POST /finance/reset?confirm=true` restores it for the demo account and clears
transactions/goals for regular accounts. Tests set `SEED_ON_STARTUP=false` and seed
reference data into an in-memory SQLite database.

## Money and dates

- Money is stored as integer VND (`BigInteger`) – no floating-point currency.
- Dates are `Date` (no timezone); timestamps are UTC `DateTime(timezone=True)`.
- Percentages/confidence are `Float` and only used for display and scoring.
- `assessment`, `settings`, `attributes` and `suggestions` use JSON to keep evaluation and
  chat history denormalized; relational data that must be queried stays in columns.

## Operational notes

- Use a pooled PostgreSQL connection in production; SQLite is for local/tests only.
- The in-process AI rate limiter is per worker. For multiple workers, replace
  `app/core/rate_limit.py` with Redis.
- Back up `users`, `financial_profiles`, `transactions`, `goals` and `goal_contributions`
  together – balances are maintained alongside ledger rows.
