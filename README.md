# FinPilot – AI Personal Finance & Smart Purchasing Assistant

A full-stack Vietnamese personal-finance assistant: cash-flow tracking, savings goals,
a local-OCR receipt scanner, a BUY / WAIT / AVOID purchase coach, and an AI coach backed by Gemini.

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

### 3. Receipt scanner OCR (PaddleOCR – free, runs locally)

The Smart Receipt Scanner (`/dashboard/scanner`) runs **PaddleOCR** on the backend. No paid
API, billing, Gemini or other external OCR/AI service is involved; after the one-time model
download it works offline. Tesseract is kept only as an automatic fallback.

**Model selection.** PaddleOCR 3.8 maps `lang="vi"` to the official **PP-OCRv6** models, whose
single recognition model covers 50 languages, including Vietnamese and English. FinPilot uses
the *small* tier by default:

| Module | Official model | Why |
|---|---|---|
| Text detection | `PP-OCRv6_small_det` | ~2–5 s per receipt on CPU; `PP-OCRv6_medium_det` was ~10× slower for no gain on receipts |
| Text recognition | `PP-OCRv6_small_rec` | Vietnamese + English; reads amounts as well as `medium`. `latin_PP-OCRv5_mobile_rec` dropped Vietnamese letters and misread digits |
| Text-line orientation | `PP-LCNet_x1_0_textline_ori` | Upside-down lines (180°) |

The page orientation classifier and UVDoc unwarping are disabled: in tests the classifier
rotated an upright photo by 270°, and unwarping is slow on CPU. Instead, FinPilot detects
sideways or upside-down pages from the text boxes and compares the rotated reads. With a GPU,
set `PADDLE_OCR_DET_MODEL=PP-OCRv6_medium_det`, `PADDLE_OCR_REC_MODEL=PP-OCRv6_medium_rec` and
`PADDLE_OCR_DEVICE=gpu:0` for better Vietnamese diacritics.

**Setup.** PaddlePaddle has no wheels for Python 3.14 yet, so the backend needs **Python
3.9–3.13** for PaddleOCR. On Windows, put the virtualenv **outside OneDrive-synced folders**:
OneDrive turns files inside a venv into cloud placeholders and breaks `pip`/`uv`.

```powershell
# Windows (uv downloads a standalone Python 3.13; your system Python is untouched)
python -m pip install uv
python -m uv venv "$env:LOCALAPPDATA\FinPilot\venv" --python 3.13
cd backend
python -m uv pip install --link-mode=copy --python "$env:LOCALAPPDATA\FinPilot\venv\Scripts\python.exe" -r requirements-ocr.txt
& "$env:LOCALAPPDATA\FinPilot\venv\Scripts\python.exe" -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

```bash
# macOS / Linux
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements-ocr.txt
```

`requirements-ocr.txt` adds `paddlepaddle==3.2.2` (3.3.x crashes in its oneDNN CPU kernels on
Windows) and `paddleocr 3.8.x` on top of `requirements.txt`. **Weights are downloaded
automatically** the first time the models load (≈50 MB, needs Internet once) into
`~/.paddlex/official_models/` (Windows: `C:\Users\<you>\.paddlex\official_models`). Set
`PADDLE_OCR_MODEL_DIR` to use another folder. Nothing is vendored or cloned into the repo.
The backend loads the models in a background thread at startup (`PADDLE_OCR_PRELOAD=true`),
so the API is reachable at once. Check with `GET /api/scanner/ocr-status` (signed in): it
should report `engine: "paddleocr"`, the two model names and `modelsLoaded: true`. All
`OCR_*` / `PADDLE_OCR_*` settings are listed in `backend/.env.example`.

**What happens to an upload.** The image is validated, then:
1. Perspective is kept as photographed (PaddleOCR detects tilted lines itself).
2. Low-light photos get a contrast stretch.
3. Narrow photos are upscaled to 960 px and wide ones are reduced to 1600 px.
4. Very long receipts are read in overlapping tiles, so small print is never shrunk.
5. Every recognised text box is kept with its polygon, bounding box and score, and the boxes
   are grouped into visual rows in reading order, compensating for skew.

The response contains `rawOcr`, the complete output with nothing filtered out, and
`extractedData`, the merchant, date, total, subtotal, tax, discount and items from the
separate rule-based parser. Fields that cannot be identified are `null`; nothing is invented.

**Tesseract fallback (optional).** When PaddleOCR is not installed (e.g. Python 3.14) or its
models cannot be loaded, the scanner uses Tesseract with a visible warning
(`OCR_FALLBACK_TESSERACT=true`). If neither is available it returns `503 ocr_unavailable`, and
the page still allows manual entry. `OCR_ENGINE=tesseract` forces the old engine. Tesseract
setup:

**Windows**

```powershell
winget install --id UB-Mannheim.TesseractOCR -e
# Language data into the project (no admin rights needed; folder is git-ignored)
cd backend
mkdir tessdata
Invoke-WebRequest https://github.com/tesseract-ocr/tessdata/raw/main/vie.traineddata -OutFile tessdata\vie.traineddata
Copy-Item "C:\Program Files\Tesseract-OCR\tessdata\eng.traineddata","C:\Program Files\Tesseract-OCR\tessdata\osd.traineddata" tessdata\
```

**macOS / Linux**

```bash
brew install tesseract tesseract-lang          # macOS
sudo apt install tesseract-ocr tesseract-ocr-vie   # Debian/Ubuntu
```

`requirements.txt` already contains `pytesseract` and `Pillow`; restart the backend. The backend finds Tesseract on `PATH` or in
`C:\Program Files\Tesseract-OCR`, and uses `backend/tessdata/` when it exists. Override with
`TESSERACT_CMD`, `TESSDATA_DIR`, `OCR_LANGUAGES` (default `vie+eng`) and
`OCR_TIMEOUT_SECONDS` in `backend/.env`. Check the setup with
`GET /api/scanner/ocr-status` (signed in): it should report `available: true` and
languages `eng`, `vie`.

**OCR accuracy benchmark.** Put real receipt photos in `backend/tests/data/real_receipts/`
(git-ignored; ground truth in `backend/tests/data/real_receipts.json`) and run
`python scripts/receipt_benchmark.py --engine=paddle` (or `--engine=tesseract`) in `backend/`.
It reports per field how often the value is correct, missing, wrong-but-flagged, or
wrong-and-unflagged, on the photos and on tilted, low-light, blurry and keystoned copies.
`tests/test_paddle_ocr.py` and `tests/test_real_receipt_benchmark.py` fail if any field is
ever wrong without a review flag. Debug a bad scan with `GET /api/scanner/receipts/{scanId}`
(stored `rawOcr` + `extractedData`), `python scripts/scan_files.py <image>[#tilted] --lines`
or `python scripts/paddle_lines.py <image> --segments` (boxes with coordinates).
`python scripts/render_samples.py <dir>` writes the synthetic Vietnamese test receipts
(clean, photo, blurry, rotated 90°/180°, long) as image files. In mock mode (no backend) OCR
is not available; manual entry still works.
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
| `bun run build` | Production build (Next.js server build) |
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
| `/dashboard/transactions` | Search/filter, add/edit/delete, CSV / Excel (.xlsx) import, summary totals |
| `/dashboard/goals` | Goals CRUD, contributions, projections |
| `/dashboard/scanner` | Receipt photo → local OCR → editable review (merchant, date, total, currency, category, items) → saved as a transaction |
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
      receipt/                engine.py (engine choice), paddle_ocr.py (PaddleOCR, primary),
                              ocr.py (Tesseract fallback + shared image checks),
                              parser.py (OCR-independent field extraction), service.py
      ai/                     Gemini provider loop, finance tools, fallback coach, sessions
    main.py                   FastAPI app, CORS, error handlers, startup seeding
  alembic/                    Migration environment + initial schema
  tests/                      pytest suite (auth, CRUD, finance, goals, purchase, AI, isolation)
  requirements.txt            base dependencies (any Python 3.11+)
  requirements-ocr.txt        + PaddleOCR (Python 3.9–3.13)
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
- CORS restricted to `CORS_ORIGINS`; uploads limited to 8 MB and validated as images/CSV/XLSX (zip-bomb and row limits for Excel).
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
returns `mode: "fallback"`; the UI stays functional. The receipt scanner does not use Gemini.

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
- Uploaded images are not persisted (only the OCR output and extracted data).
- Receipt OCR: PaddleOCR needs Python ≤3.13 until PaddlePaddle ships 3.14 wheels; CI
  (Python 3.12, no PaddlePaddle) runs the PaddleOCR unit/API tests with fake OCR output and
  skips the real-model tests. PDF and HEIC uploads are not supported. A brand printed only as
  a logo (e.g. WinMart) is not text, so the merchant stays empty for the user to fill in.
- Transactions table paginates client-side; the API already supports server pagination.
- Financial results are illustrative and not investment advice.
