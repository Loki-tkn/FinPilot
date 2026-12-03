# FinPilot – Team Plan (3 people)

The frontend and backend are split along the existing service boundaries, so each stream can
ship independently. Every stream owns its files, its tests and its slice of the API contract.

## Shared rules

- Contracts live in `types/index.ts` and `API_CONTRACT.md`; change them in the same PR.
- Amounts are integer VND, dates `YYYY-MM-DD`, JSON camelCase.
- Mutating financial routes need confirmation (`confirm=true`) and a UI dialog.
- Never put Gemini keys, JWT secrets or database URLs in client code or git.
- Definition of done per task: typecheck + backend tests + manual smoke of the affected flow.

---

## Stream A – Finance core & auth (backend-leaning)

**Owner files:** `backend/app/core/`, `backend/app/db/`, `backend/app/models/`,
`backend/app/api/routes/auth.py`, `finance.py`, `transactions.py`, `profile.py`,
`backend/app/services/finance/`, `backend/tests/test_auth.py`, `test_transactions.py`,
`test_finance.py`, `test_profile.py`, `test_isolation.py`.

**Done**
- Register/login/demo, bcrypt hashing, JWT, per-user isolation.
- Snapshot, overview KPIs, monthly summary, transaction CRUD/search/filter/pagination.
- CSV import with per-row error reporting and balance updates.
- Profile/settings merge (camelCase JSON), reset with confirmation.

**Next**
- Refresh tokens / token revocation table.
- Budget rules per category and alerts.
- Server-side pagination in the transactions table UI (currently client-side paging on the
  snapshot) – reuse `GET /transactions`.
- Export CSV/PDF statements.

---

## Stream B – Goals, scanner & purchase coach (full-stack)

**Owner files:** `backend/app/services/goals/`, `backend/app/services/purchase/`,
`backend/app/services/receipt/`, `backend/app/api/routes/goals.py`, `scanner.py`,
`purchase.py`, `app/dashboard/goals/`, `purchase/`, `scanner/`,
`components/goals/`, `components/purchase/`, `lib/purchase-engine.ts`,
`services/goals.service.ts`, `scanner.service.ts`, `purchase.service.ts`.

**Done**
- Goals CRUD, contribution validation (balance + remaining), projections, audit trail.
- Smart Receipt Scanner: local Tesseract OCR → merchant/date/total/currency/items/category with
  confidence + review flags → editable review form → saved via `POST /transactions`.
- Deterministic BUY/WAIT/AVOID/INSUFFICIENT_DATA engine with affordability, safety buffer,
  goal delays, 6-month projection; assessment persistence and confirmed purchase recording.
- Frontend: async assessment, confirmation dialog, CSV import button.

**Next**
- Compare multiple offers/prices for the same product.
- Store compressed receipt thumbnails (object storage) for a scan history UI.
- PDF receipts and perspective correction for skewed phone photos.
- Category budgets that feed the purchase score.
- Extract the shared scoring rules into a documented spec for product/design review.

---

## Stream C – AI coach & platform (backend/infra)

**Owner files:** `backend/app/services/ai/`, `backend/app/core/gemini_client.py`,
`backend/app/api/routes/coach.py`, `app/dashboard/coach/`, `services/coach.service.ts`,
`backend/app/main.py`, `alembic/`, deployment/env docs.

**Done**
- Gemini chat via REST with function calling (`get_finance_overview`,
  `get_spending_summary`, `get_cashflow`, `get_goals`, `get_recent_transactions`,
  `simulate_purchase`).
- Server-side calculations only; no database access from the model; trimmed history;
  per-user hourly rate limit; message/token caps; deterministic fallback when Gemini is
  unavailable; session history stored and isolated per user.
- Coach UI loads the server session, sends messages, resets conversations.

**Next**
- Streaming responses (SSE) and typing indicators tied to real tokens.
- Persist a structured summary of each conversation for long-term memory.
- Move the rate limiter to Redis before scaling beyond one worker.
- Add prompt-injection tests (user text must not alter tool policy).
- Observability: request IDs, Gemini latency/error metrics, cost per user.

---

## Suggested milestone order

1. **M1 – Demo-ready (done):** auth, finance, goals, scanner, purchase, coach, docs, tests.
2. **M2 – Trust:** refresh tokens, rate limiting in Redis, audit log for balance changes,
   backup/restore runbook.
3. **M3 – Insight:** budgets, recurring transactions, multi-offer comparison.
4. **M4 – Production:** Postgres managed instance, HTTPS, secret manager, CI
   (`pytest` + `tsc` + `next build`), staging environment with separate Gemini key.

## Local workflow

```bash
# Frontend
bun install
bun run dev            # mock mode
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api bun run dev   # API mode

# Backend
cd backend
python -m pip install -r requirements.txt
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --port 8000
python -m pytest -q
```
