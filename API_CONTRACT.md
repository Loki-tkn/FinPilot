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
| POST | `/transactions/import` | multipart `file` (CSV, `.xlsx`, `.xlsm`, `.xls`, ≤ 8MB), optional `password` | `200` `CsvImportResult` |

`TransactionInput`: `{title, amount>0, type, category, date, note?, merchant?}`.

Import (`app/services/finance/importer.py`). The format is detected from the content:
CSV (UTF-8 / UTF-16 / Windows-1258; `,` `;` tab or `|`), `.xlsx`/`.xlsm` (openpyxl), legacy
`.xls` (xlrd), and password-protected Excel files (`422 file_password_required` →
resend with `password`; wrong password → `422 file_password_invalid`; the password is used in
memory only). PDF → `415`. Max 10.000 rows; every sheet is searched for a header row
(preamble rows above it are fine).

Columns are matched by name, accent-insensitive, Vietnamese or English (e.g. `Số tiền`,
`Thời gian`, `Nội dung`/`Diễn giải`/`Loại giao dịch`, `Ghi nợ`/`Ghi có`, `Tên định danh tài
khoản nhận`, `Mã giao dịch`, `Trạng thái`), and unknown columns are inferred from content.
Signed amounts (`-17,000`, `(17.000)`) are spending, positives are income in a signed file;
debit/credit columns decide direction; failed/cancelled rows are skipped; transaction IDs are
stored in the note (`Mã GD: …`) and rows already imported are counted as `duplicates`.
Category comes from a category column (ids or Vietnamese labels) or is suggested from the
text. Amounts must be whole VND.

Simple template columns still work: `title,amount,type,category,date,merchant,note`. `type` accepts
`income|expense|thu|chi`, dates accept `YYYY-MM-DD` or `DD/MM/YYYY`, unknown categories
fall back to `other`. Invalid rows are skipped and reported per line (max 20 messages),
imported rows update the balance atomically in one commit.

`CsvImportResult`: `{imported, skipped, duplicates, errors[], columns{field: fileColumn}, snapshot}`.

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

## Products, receipt scanner and purchase

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/products` | Seeded catalogue (11 products) |
| GET | `/products/{id}` | Single product |
| POST | `/scanner/receipt` | multipart `file` (JPEG/PNG/WebP/BMP/TIFF, magic-bytes checked, ≤ 8MB, rate-limited). Local PaddleOCR (Tesseract fallback); does **not** create a transaction |
| GET | `/scanner/ocr-status` | `{available, engine, version, languages, models, modelsLoaded, cacheDir, reason}` diagnostics |
| GET | `/scanner/receipts/{scanId}` | Debug record of one of your scans: stored `rawOcr`, `extractedData`, engine/model info, preprocessing steps, summary, checks (`404` for other users' scans) |
| POST | `/purchase/analyses` | `{productId?, product?, price}` |
| GET | `/purchase/analyses?limit=20` | Latest analyses for the caller |
| POST | `/purchase/purchases` | `{analysisId, confirm:true, title?}` |
| POST | `/purchase/whatif` | Read-only what-if recalculation `{monthlyIncome?, monthlyExpenseDeltaPercent?, goalContributionDelta?, price?, productId?, productName?, intent?}` |

Receipt scan response (`ReceiptScanResult`). Every field is
`{value, confidence, needsReview, source}`; `value` is `null` when it could not be read –
nothing is guessed:

```jsonc
{
  "scanId": "…", "engine": "paddleocr", "languages": "vi+en", "ocrConfidence": 0.98,
  "merchant": { "value": "NHÀ THUỐC LONG CHÂU", "confidence": 0.82, "needsReview": false, "source": "NHÀ THUỐC LONG CHÂU" },
  "date":     { "value": "2025-04-07", "confidence": 0.96, "needsReview": false, "source": "Ngày 7 tháng 4 năm 2025" },
  "total":    { "value": 1250000, "confidence": 0.89, "needsReview": false, "source": "Tổng thanh toán: 1.250.000 VNĐ" },
  "currency": { "value": "VND", "confidence": 0.91, "needsReview": false },
  "category": { "value": "health", "confidence": 0.82, "needsReview": false, "source": "từ khóa: nha thuoc" },
  "amountVnd": 1250000,          // null when the receipt is not in VND (no exchange rate is invented)
  "items": [{ "name": "Panadol Extra", "quantity": 2, "unitPrice": 25000, "amount": 50000, "confidence": 0.91 }],
  "reviewFields": [],            // fields with value null or confidence < 0.8
  "warnings": [],
  "rawText": "…",                // = rawOcr.text
  "rawOcr": {                    // complete OCR output in reading order; nothing filtered out
    "engine": "paddleocr", "models": ["PP-OCRv6_small_det", "PP-OCRv6_small_rec"], "languages": "vi+en",
    "text": "NHÀ THUỐC LONG CHÂU\n…",
    "lines": [                   // visual rows, top to bottom; boxes side by side, left to right
      { "index": 6, "text": "Tổng thanh toán: 1.250.000 VNĐ", "confidence": 0.99, "bbox": [55, 560, 610, 600], "boxIndexes": [9, 10] }
    ],
    "boxes": [                   // every recognised text box, also low-confidence ones
      { "index": 9, "row": 6, "text": "Tổng thanh toán:", "confidence": 0.99,
        "bbox": [55, 562, 300, 598], "polygon": [[55, 562], [300, 562], [300, 598], [55, 598]] }
    ],
    "meanConfidence": 0.98, "wordCount": 40,
    "pageWidth": 990, "pageHeight": 616, "rotation": 0, "seconds": 1.7   // bbox coordinates refer to this page
  },
  "extractedData": {             // parsed from rawOcr by the rule-based parser; null = not identifiable
    "merchant": { … }, "date": { … }, "total": { … }, "currency": { … },
    "subtotal": null, "tax": null, "discount": null,
    "items": [{ "name": "Panadol Extra", "quantity": 2, "unitPrice": 25000, "amount": 50000, "discount": null, "confidence": 0.91 }]
  },
  "scannedAt": "…"
}
```

`rawOcr.boxes[].bbox` is `[left, top, right, bottom]` in pixels of the page that was OCR'd
(after rotation/scaling; size in `pageWidth`/`pageHeight`). With the Tesseract fallback,
`boxes` is empty and `lines` have no `bbox`. Boxes below 0.5 confidence stay in `rawOcr` but
are not used by the parser.

Also returned: `summary` `{subtotal?, discount?, tax?, service?, paid?, change?}` (each a field
object, read from the receipt, never computed), `taxIncluded`, `checks[] {name, status: ok|mismatch|info, message}`
(subtotal − discount + tax = total, paid − change = total, item sum), `items[].discount`,
`preprocessing[]` (crop / perspective / rotation / scaling applied) and `ocrVariants[]`
`{name, psm, words, confidence, chosen}`.

How it reads a photo with PaddleOCR (PP-OCRv6 small, local): low-light contrast stretch,
narrow photos upscaled to 960 px and wide ones reduced to 1600 px, very long receipts OCR'd
in overlapping tiles. Sideways (90°/270°) and upside-down pages are detected from the text
boxes and the rotated reads are compared. Boxes are grouped into rows with skew compensation.
The parser is independent of the engine. A total that does not add up is replaced only by
another *printed* value that does, and is always flagged for review. With the Tesseract
fallback, several preprocessings are OCR'd and fields are voted across passes (`ocrVariants`).

Errors: `415 unsupported_media_type` (PDF, HEIC, non-image), `413` (> 8MB),
`422 image_too_small | validation_error (corrupt file) | ocr_no_text | image_unreadable (blurry) | receipt_not_detected | ocr_failed`,
`503 ocr_unavailable` (neither PaddleOCR nor Tesseract available), `504 ocr_timeout` (Tesseract).

Scanning never creates a transaction. The user reviews and edits the fields, then saves with
the regular `POST /transactions` (`type: "expense"`, `merchant`, `note`), so the Dashboard,
the Transactions page and the AI Coach tools all read the same rows. Each scan writes an audit
row to `product_scans` with `source = "receipt"`, `provider = "paddleocr"` (or `"tesseract"`)
and `raw_extraction` = `{rawOcr, extractedData, engineInfo, fields, summary, items, checks, …}`,
readable only by its owner through `GET /scanner/receipts/{scanId}`. The image itself is not
stored.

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
| `scannerService.scanReceipt` | `POST /scanner/receipt` (saved via `transactionsService.create`) |
| `purchaseService.assess` | `POST /purchase/analyses` |
| `purchaseService.record` | `POST /purchase/purchases` |
| `coachService.startConversation` | `POST /coach/sessions` |
| `coachService.send` | `POST /coach/sessions/{id}/messages` |

Mock mode (`NEXT_PUBLIC_API_BASE_URL` empty) implements the same contracts locally, so the UI
and types are unchanged when switching.
