# FinPilot API Contract

Base URL (development): `http://127.0.0.1:8000/api`
Interactive docs: `http://127.0.0.1:8000/docs`

All amounts are **integers in VND**. Dates are `YYYY-MM-DD`; timestamps are ISO-8601.
Response bodies use **camelCase** and match the TypeScript interfaces in `types/index.ts`.
Requests also accept camelCase only (snake_case is not accepted for request bodies).

## Authentication

Send `Authorization: Bearer <accessToken>` on every route except `POST /auth/register`,
`POST /auth/login`, `POST /auth/demo`, `GET /health` and `/docs`.

| Method | Path | Body | Response |
| --- | --- | --- | --- |
| POST | `/auth/register` | `{name, email, password, monthlyIncome?}` | `201` `TokenOut` |
| POST | `/auth/login` | `{email, password}` | `200` `TokenOut` |
| POST | `/auth/demo` | – | `200` `TokenOut` (seeds the demo account if missing) |
| GET | `/auth/me` | – | `200` `AuthSession` |
| POST | `/auth/logout` | – | `204` (client drops the JWT) |

```jsonc
// TokenOut
{
  "accessToken": "eyJ…",
  "tokenType": "bearer",
  "expiresIn": 604800,
  "session": {
    "email": "demo@finpilot.vn",
    "name": "Nguyễn Minh Anh",
    "signedInAt": "2026-11-27T08:00:00Z",
    "isDemo": true
  }
}
```

Passwords: minimum 6 characters, maximum 72 bytes, bcrypt cost 12. Emails are unique
(case-insensitive) and normalized to lowercase. JWTs are HS256, 7 days by default.

## Error envelope

Every non-2xx response:

```jsonc
{ "detail": "Email hoặc mật khẩu không đúng.", "code": "invalid_credentials" }
```

Validation errors add `errors: [{field, message}]` with status `422`.

| Status | When |
| --- | --- |
| `400` | Business rule (e.g. `insufficient_balance`, `contribution_exceeds_remaining`) |
| `401` | Missing/expired token, wrong credentials |
| `404` | Resource not found **or owned by another user** |
| `409` | Duplicate email (`email_taken`), analysis already recorded (`already_recorded`) |
| `413` | Upload too large |
| `422` | Invalid body/query (`validation_error`) |
| `428` | Destructive financial operation without `confirm=true` (`confirmation_required`) |
| `429` | AI rate limit reached (`rate_limited`) |
| `500` | Unexpected server error (no internals leaked) |

## Confirmation rule

Operations that change financial records require an explicit confirmation, enforced by the
server as well as the UI:

- `DELETE /transactions/{id}?confirm=true`
- `DELETE /goals/{id}?confirm=true`
- `POST /finance/reset?confirm=true`
- `POST /purchase/purchases` with `{"confirm": true}`

The frontend shows a confirmation dialog first and only then sends the confirmed request.
Goal contributions are confirmed by the dedicated contribution dialog and validated against
the available balance.

## Finance

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/finance/snapshot` | `{profile, balance, transactions[], goals[]}` – the shape every mutation returns |
| GET | `/finance/overview` | Dashboard KPIs, 6-month cash flow, category spending, safe-to-spend |
| GET | `/finance/summary?month=YYYY-MM` | Totals + category breakdown for one month |
| GET | `/finance/insights` | Data quality (0–100), anomalies, recurring expenses, 3 scenarios, bootstrap P10/P50/P90 |
| GET | `/methodology` | Versioned `methodology-v1` rules, heuristics, rationales and disclaimer |
| POST | `/finance/reset?confirm=true` | Demo account → seed data; other accounts → empty wallet |

`GET /transactions` returns `TransactionPage`:

```jsonc
{
  "items": [ /* Transaction[] */ ],
  "total": 66,
  "page": 1,
  "pageSize": 20,
  "pages": 4,
  "totals": { "income": 38500000, "expense": 19440000 }
}
```

Query parameters: `search` (title/merchant/note), `type` (`income|expense`), `category`,
`month` (`YYYY-MM`), `sort` (`newest|oldest|amount-desc|amount-asc`), `page`, `pageSize`
(max 100). Invalid values return `422`.

### Transactions

| Method | Path | Body | Response |
| --- | --- | --- | --- |
| GET | `/transactions` | – | `TransactionPage` |
| POST | `/transactions` | `TransactionInput` | `201` `FinanceSnapshot` |
| PUT | `/transactions/{id}` | `TransactionInput` | `200` `FinanceSnapshot` |
| DELETE | `/transactions/{id}?confirm=true` | – | `200` `FinanceSnapshot` |
| POST | `/transactions/import` | multipart `file` (CSV) | `200` `CsvImportResult` |

`TransactionInput`: `{title, amount>0, type, category, date, note?, merchant?}`.

CSV columns: `title,amount,type,category,date,merchant,note`. `type` accepts
`income|expense|thu|chi`, dates accept `YYYY-MM-DD` or `DD/MM/YYYY`, unknown categories
fall back to `other`. Invalid rows are skipped and reported per line (max 20 messages),
imported rows update the balance atomically in one commit.

`CsvImportResult`: `{imported, skipped, errors[], snapshot}`.

### Profile

`PATCH /profile` accepts any subset of
`{name, email, phone, city, jobTitle, monthlyIncome, settings}` and returns a
`FinanceSnapshot`. `settings` is merged key-by-key (camelCase):
`{currency, locale, safetyBufferMonths, savingsTargetPercent, notifyBudgetAlerts,
notifyWeeklyDigest, notifyGoalMilestones, hiddenBalance}`.

## Goals

| Method | Path | Body | Response |
| --- | --- | --- | --- |
| GET | `/goals` | – | `Goal[]` |
| POST | `/goals` | `GoalInput` | `201` `FinanceSnapshot` |
| PUT | `/goals/{id}` | `GoalInput` | `200` `FinanceSnapshot` |
| DELETE | `/goals/{id}?confirm=true` | – | `200` `FinanceSnapshot` |
| POST | `/goals/{id}/contributions` | `{amount>0}` | `200` `FinanceSnapshot` |
| GET | `/goals/{id}/projection` | – | `GoalProjection` |

`GoalInput`: `{name, targetAmount, savedAmount, deadline, category, monthlyContribution,
color, icon, note?}`; `savedAmount <= targetAmount`.

Contribution rules: `amount <= available balance` (else `400 insufficient_balance`),
`amount <= remaining` (else `400 contribution_exceeds_remaining`), completed goal →
`400 goal_completed`. A contribution writes a `goal_contributions` audit row, increases
`savedAmount` and decreases the wallet balance in one transaction.

`GoalProjection`: `{goalId, percent, remaining, monthsToComplete|null, monthsLeft,
onTrack, neededPerMonth}`.

## Products, scanner and purchase

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/products` | Seeded catalogue (11 products) |
| GET | `/products/{id}` | Single product |
| POST | `/scanner/scan` | multipart: `file?` (JPEG/PNG/WebP magic-bytes checked, ≤ 8MB, rate-limited), `name?`, `price?` |
| POST | `/purchase/analyses` | `{productId?, product?, price}` |
| GET | `/purchase/analyses?limit=20` | Latest analyses for the caller |
| POST | `/purchase/purchases` | `{analysisId, confirm:true, title?}` |
| POST | `/purchase/whatif` | Read-only what-if recalculation `{monthlyIncome?, monthlyExpenseDeltaPercent?, goalContributionDelta?, price?, productId?, productName?, intent?}` |

Scanner response (`ScanResult` + server fields):

```jsonc
{
  "product": { "id": "prod-iphone-16-pro", "name": "iPhone 16 Pro Max 256GB", "...": "..." },
  "confidence": 0.97,
  "source": "image",           // or "manual"
  "scannedAt": "2026-11-27T08:10:00Z",
  "attributes": [{ "label": "Thương hiệu", "value": "Apple" }],
  "scanId": "…",
  "provider": "gemini"          // or "heuristic" when no Gemini key is configured
}
```

Product extraction (vision) is separate from purchase evaluation: the scanner extracts
name/brand/category/price and persists a `product_scans` row; it never returns BUY/WAIT/AVOID.

`POST /purchase/analyses` accepts either a catalogue `productId` **or** a full custom
`product` object plus `price`; it persists the assessment and returns
`{id, product, price, assessment, createdAt}`.

`assessment.decision` ∈ `BUY | WAIT | AVOID | INSUFFICIENT_DATA`. `INSUFFICIENT_DATA` is
returned when there are no transactions in the last three months **and** monthly income is 0.

`POST /purchase/purchases` requires confirmation, rejects re-use of an analysis (`409`) and
insufficient balance (`400`), then creates an expense transaction and returns
`{transactionId, snapshot}`.

## AI Coach

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/coach/starters` | Suggested questions |
| POST | `/coach/sessions` | Creates a session with a data-grounded welcome message |
| GET | `/coach/sessions` | 20 most recent sessions with messages |
| GET | `/coach/sessions/{id}` | One session (404 for another user's session) |
| DELETE | `/coach/sessions/{id}` | `204` |
| GET | `/coach/sessions/{id}/tool-calls` | Audit log of executed tools and evidence IDs for the session |
| POST | `/coach/sessions/{id}/messages` | `{content: 1..2000 chars}` |

Reply:

```jsonc
{
  "sessionId": "…",
  "message": {
    "id": "…",
    "role": "assistant",
    "content": "Tháng này bạn đã chi …",
    "createdAt": "2026-11-27T08:20:00Z",
    "suggestions": ["…"],
    "evidence": [ /* Evidence[] */ ],
    "caveats": ["…"],
    "verification": { "status": "passed", "orphanNumbers": 0 },
    "mode": "gemini"
  },
  "mode": "gemini",     // or "fallback" when Gemini is unavailable or verifier blocked
  "toolsUsed": ["get_finance_overview", "simulate_purchase"],
  "evidence": [ /* Evidence[] */ ],
  "caveats": ["…"],
  "verification": { "status": "passed", "orphanNumbers": 0 }
}
```

Limits: `AI_RATE_LIMIT_PER_HOUR` requests per user per hour (in-process limiter), last
`AI_MAX_HISTORY_MESSAGES` messages sent as context, `AI_MAX_OUTPUT_TOKENS` output budget,
2000-character user messages. Gemini runs a 2-step pipeline (function calling to collect
`{result, evidence[]}` → JSON writer using `[[Ex]]` placeholders → verifier + VN renderer).
Purchase questions enforce `simulate_purchase`. On missing key, invalid JSON, or orphan-number
violation, the server uses the deterministic fallback grounded in the same tools and evidence.

### AI tools (Gemini function calling)

The model can only request these read-only backend functions; it never touches SQL, and
transaction titles/notes are PII-anonymized:

- `get_finance_overview`
- `get_spending_summary {month?}`
- `get_cashflow {months?}`
- `get_goals`
- `get_recent_transactions {limit?}`
- `simulate_purchase {price, product_name?, intent?}`
- `get_financial_insights`

Tool arguments are executed with the authenticated user's `user_id`; tool results contain
aggregates, not account identifiers, notes or credentials. `simulate_purchase` uses the
same deterministic engine as the REST endpoint.

## Health

`GET /health` → `{status: "ok", service: "finpilot-api", environment: "development"}`.

## Frontend ↔ endpoint map

| `services/` call | Endpoint |
| --- | --- |
| `authService.signIn` | `POST /auth/login` |
| `authService.signUp` | `POST /auth/register` |
| `financeService.getSnapshot` | `GET /finance/snapshot` |
| `financeService.resetDemoData` | `POST /finance/reset?confirm=true` |
| `transactionsService.list` | `GET /transactions` (unwraps `items`) |
| `transactionsService.create` | `POST /transactions` |
| `transactionsService.update` | `PUT /transactions/{id}` |
| `transactionsService.remove` | `DELETE /transactions/{id}?confirm=true` |
| `transactionsService.importCsv` | `POST /transactions/import` |
| `goalsService.create/update` | `POST/PUT /goals` |
| `goalsService.remove` | `DELETE /goals/{id}?confirm=true` |
| `goalsService.contribute` | `POST /goals/{id}/contributions` |
| `profileService.update` | `PATCH /profile` |
| `scannerService.scan` | `POST /scanner/scan` |
| `purchaseService.assess` | `POST /purchase/analyses` |
| `purchaseService.record` | `POST /purchase/purchases` |
| `coachService.startConversation` | `POST /coach/sessions` |
| `coachService.send` | `POST /coach/sessions/{id}/messages` |

Mock mode (`NEXT_PUBLIC_API_BASE_URL` empty) implements the same contracts locally, so the UI
and types are unchanged when switching.
