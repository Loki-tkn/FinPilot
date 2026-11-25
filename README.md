# FinPilot – AI Personal Finance & Smart Purchasing Assistant

A complete frontend prototype for a Vietnamese personal-finance SaaS: cash-flow tracking, savings
goals, product scanning, a BUY / WAIT / AVOID purchase coach and a mock AI coach.

Built with **Next.js (App Router)**, **TypeScript**, **Tailwind CSS**, **shadcn/ui-style Radix
components**, **Lucide React** and **Recharts**. No backend, database, real authentication or AI
calls — everything runs locally and persists in the browser.

## Getting started

Requirements: Node.js 18.17+ or Bun.

```bash
bun install      # or: npm install
bun run dev      # or: npm run dev
```

Open http://localhost:3000.

Other scripts:

```bash
bun run typecheck   # tsc --noEmit
bun run build       # production build
bun run start       # serve the production build
```

## Demo account

- Email: `demo@finpilot.vn`
- Password: `finpilot2026`

The login page has a one-click **“Đăng nhập bằng tài khoản demo”** button. Registration also works
and bootstraps the demo profile with the name/income you enter. No credential is verified by a
server; the session is stored in `localStorage`.

## Routes

| Route | Description |
| --- | --- |
| `/` | Marketing landing page with a data-driven product preview |
| `/login` | Login + demo account access |
| `/register` | Registration with profile bootstrap |
| `/dashboard` | Balance, income, expenses, 6-month cash flow, category donut, recent transactions, goals, insights |
| `/dashboard/transactions` | Searchable/filterable transaction list, add/edit modal, delete confirm, summary totals |
| `/dashboard/goals` | Savings goals with progress, create/edit, contribute, delete |
| `/dashboard/scanner` | Image upload + manual input, simulated scan with confidence and attributes |
| `/dashboard/purchase` | Product picker with editable price, BUY/WAIT/AVOID assessment, affordability, goal impact, 6-month simulation, record purchase |
| `/dashboard/coach` | Chat UI with keyword-matched mock coach replies grounded in the user's numbers |
| `/dashboard/settings` | Profile, safety buffer, savings target, notification prefs, demo data reset |

All dashboard pages share the navy sidebar and sticky navbar.

## Project structure

```
app/                     Routes, layouts, global styles
  dashboard/             Overview, transactions, goals, scanner, purchase, coach, settings
components/
  ui/                    shadcn/ui-style primitives on Radix (button, dialog, select, tabs…)
  layout/                Sidebar, navbar, responsive dashboard shell
  dashboard/             KPI cards, charts, insights, recent transactions
  transactions/          Filter bar, table, add/edit dialog
  goals/                 Goal card, goal form, contribution dialog
  purchase/              Balance projection chart
  shared/                Logo, icons, page header, empty/confirm states
  auth/, landing/        Auth shell and landing hero preview
mocks/                   ALL mock datasets: profile, transactions, goals, products, categories, coach scripts
services/                Data-access layer (mock today, FastAPI later)
lib/                     Formatting, derived finance calculations, purchase engine, insights, helpers
types/                   Shared TypeScript interfaces
```

### Data & business logic

- **`mocks/`** holds every dataset. UI components never contain hardcoded transactions, goals or
  products.
- **`lib/finance.ts`** derives balances, monthly cash flow, category breakdowns and goal summaries.
- **`lib/purchase-engine.ts`** is a pure, deterministic decision engine. It scores affordability,
  safety-buffer coverage, income ratio and goal delays, then returns BUY / WAIT / AVOID with reasons
  and a 6-month projection.
- **`lib/insights.ts`** produces the dashboard's coach insights.
- **`services/`** wraps all reads/writes behind async functions and returns typed snapshots, so a
  three-person team can work on dashboard, purchase flow and coach independently.

### Persistence

`mocks/store.ts` stores a versioned demo database in `localStorage` (`finpilot.db.v1`). Changes from
transactions, goals, contributions and settings survive reloads. **Cài đặt → Dữ liệu demo → Khôi
phục dữ liệu demo** resets the seed data.

## Swapping mocks for FastAPI

Services switch from local mock storage to HTTP automatically when a base URL is configured:

```bash
# .env.local
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api
```

Expected endpoints (matching the existing interfaces in `types/`):

```
GET    /finance/snapshot
POST   /finance/reset
GET    /transactions?search&type&category&month&sort
POST   /transactions
PUT    /transactions/:id
DELETE /transactions/:id
POST   /goals
PUT    /goals/:id
DELETE /goals/:id
POST   /goals/:id/contributions        { amount }
PATCH  /profile
```

The scanner and coach services are also isolated, so their mock behaviour can be replaced with a
vision endpoint and a real AI endpoint without touching the UI.

## Notes & limitations

- This is a frontend prototype: no data leaves the browser, there is no server-side auth and no
  external AI/Gemini call. Coach replies are predefined templates filled with the user's numbers.
- The scanner simulates recognition from the file name/product name and the seed catalogue; it does
  not analyse image pixels.
- Financial decisions are illustrative, not investment advice.
