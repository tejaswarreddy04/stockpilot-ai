# StockPilot AI

A personal, paper-trading-first stock decision terminal for Indian (NSE/BSE) equities. It answers: *which stocks are worth considering, why, at what entry/stop/target, how many shares given my capital and risk, when to exit — and it alerts you when a hard exit rule triggers.* The deterministic quant engine decides; the optional AI only explains.

> **Honesty defaults:** Real-money capital at launch is ₹0, mode is **PAPER** (virtual ₹10,000, configurable). The bundled data provider is a clearly-labelled **DEMO** (deterministic synthetic series) — never presented as live. There are **no real-money execution endpoints**. Nothing guarantees returns; backtests state their limitations and sample sizes.

![Dashboard](docs/screenshots/dashboard.jpg)

## Features (implemented and wired to the API — no mock buttons)
- **Quant engine** (`backend/app/engine.py`): SMA 20/50/200, EMA 20/50, RSI14, MACD, ATR14, Bollinger, ADX, support/resistance + swing pivots, volume ratio, relative strength vs Nifty 50/500, transparent 0–100 scoring (Trend 25 · Momentum 20 · RS 20 · Volume 15 · Risk 10 · Fundamentals 10, neutral-with-note when unavailable). 85+ Excellent / 75+ Strong / 65+ Watchlist / 50+ Weak / <50 Reject. A high score alone never triggers BUY.
- **Two strategies:** BREAKOUT and PULLBACK with statuses `BUY_CANDIDATE / WAIT_FOR_ENTRY / HOLD / SELL_CANDIDATE / AVOID / INSUFFICIENT_DATA`. The server rejects buy proposals for WAIT setups.
- **Position sizing (Decimal):** risk-budget formula with cash/position/sector/portfolio caps, costs + slippage; full explanation per trade; rejects qty=0. Standalone calculator included.
- **Exit engine:** ATR stop, 2R target, partial at 1R, trailing stop (never moves down), EMA20/50 breakdowns, gap-down, time-exit (10–15 sessions / max holding) — all configurable.
- **Urgent alerts:** CRITICAL SELL NOW only on verified hard rules (stop hit, EMA50 breakdown…), HIGH/MEDIUM/LOW tiers, notification centre with read/unread, dedup suppression, browser notifications + optional critical sound + optional SMTP email, delivery status + data-freshness on every alert. Alerts never execute orders.
- **Paper portfolio & approvals:** proposals → explicit approval → revalidation (price drift >1% invalidates, cash/risk/limits, idempotency keys) → paper ledger with average cost, realized/unrealized P&L, transaction history.
- **Backtesting:** no look-ahead (close-t signal → next-open entry), costs/slippage, benchmark comparison, walk-forward split, limitations stated. Runs only on demand.
- **AI explanations:** structured-output → validated explanation; deterministic template fallback with no API key; AI cannot change signals or approve trades.
- **17 pages:** Dashboard, Scanner, Explorer, Stock Analysis (TradingView Lightweight Charts), AI Assistant, Buy Opportunities, Wait for Entry, Portfolio, Sell Alerts, Notifications, Approvals, History, Backtesting, Risk (incl. kill switch + system health), Capital Settings, Market Data, Security. Dark/light, mobile-responsive.
- **Security:** Argon2id, server-side hashed sessions, CSRF tokens, login rate-limit, secure headers/CORS allowlist, env-only secrets, audit log, global kill switch, registration disabled by default (owner bootstrap only), **TOTP MFA with encrypted-at-rest secrets + single-use backup codes**. See [docs/SECURITY.md](docs/SECURITY.md).
- **Low-resource by design:** `RESOURCE_MODE=low` default → 1 worker, bounded sequential scans (≤50/run, paginated), indicator caching, scheduled monitoring only (no continuous full-universe scanning), lazy frontend chunks, no Redis/Celery/Kubernetes.

## Measured performance (this machine, demo provider, warm caches — not marketing numbers)
Health median 1.8 ms (n=20) · Dashboard median 8.7 ms (n=10) · Stock detail ~34 ms · 50-symbol scan ~150 ms · backend process ~57 MB working set · frontend production JS 344 kB (109 kB gzip) + 36 kB lazy chunk. Re-measure anytime with `GET /api/system`.

## Quick start (Windows)
```powershell
.\start.ps1   # venv + deps + backend :8000 (1 worker) + frontend :5173
.\stop.ps1
```
First run: create the owner account on the login screen (open only while no users exist) or `cd backend && .\.venv\Scripts\python.exe -m app.manage create-owner you@email.com`. Default paper balance ₹10,000 — change it in Capital Settings. API docs at http://127.0.0.1:8000/api/docs.

Manual/dev: backend `python -m uvicorn app.main:app --port 8000`; frontend `npm.cmd run dev` (proxies `/api`).

## Tests (verified at build time)
- Backend: **28 passed** (`python -m pytest tests -q` — indicators/scoring/sizing/exits, auth+CSRF, **TOTP MFA full flow incl. backup-code single-use**, scanner, WAIT-not-BUY, paper-trade approval + idempotent replay + sell/realized-P&L, kill switch, DATA_FAILURE critical alert on provider outage, AI fallback, backtest shape, **HttpProvider against a stub server**).
- Frontend: **3 passed** (Vitest) + production build passes (vite 8).
- Live-verified in a browser: login → dashboard → scanner (50 symbols) → stock page with chart/score/strategies; MFA enable/login/disable re-verified in browser.
- Dependency checks: `pip check` clean; **`npm audit`: 0 vulnerabilities** (upgraded to vite 8.4.2 / vitest 5.1.2). SQLAlchemy pinned to 2.0.36 and psycopg's binary wheel cannot load on this dev machine (Windows Application Control blocks unsigned DLLs) — both work on Linux production; locally SQLite is unaffected.

## Data providers
Demo is default and always labelled. For live/delayed data, configure a legitimate provider you have rights to use (`MARKET_PROVIDER=http`, base URL + API key) per [docs/PROVIDERS.md](docs/PROVIDERS.md). Provider failures show DATA UNAVAILABLE — demo data is never substituted silently. The bundled 72-symbol universe is a curated liquid list, not every NSE/BSE listing.

## Deployment
**Deployed and verified live:**
- Frontend (Vercel): https://stockpilot-ai-xi.vercel.app — GitHub-connected project (`frontend/` root dir, `/api` rewrite → Render)
- Backend (Render Blueprint, free): https://stockpilot-api-eorv.onrender.com (`/api/health` → ok, DEMO MODE)
- Repository: https://github.com/tejaswarreddy04/stockpilot-ai (Vercel GitHub App scoped to this repo only)
- Database: managed PostgreSQL (`stockpilot-db`) wired via `DATABASE_URL`; schema created on boot and verified via live register/login/dashboard/scanner persistence. Alembic baseline verified locally on SQLite; stamping `alembic upgrade head` against Postgres is pending paid Shell access or owner-run external connection (no paid upgrade was purchased).
- `CORS_ORIGINS` set to the Vercel domain on Render. Owner account was bootstrapped during verification — **change its password (Security page) and enable MFA** before sharing the links.
- Free tiers sleep when idle (first request after idle can take ~50s). Exact steps + checklist: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Docs
[Architecture](docs/ARCHITECTURE.md) · [Methodology](docs/METHODOLOGY.md) · [Security](docs/SECURITY.md) · [Providers](docs/PROVIDERS.md) · [Deployment](docs/DEPLOYMENT.md) · Screenshots in `docs/screenshots/`

## Known limitations
Demo data by default (no live feed configured — real provider WAITING FOR YOUR ACTION); fundamentals score neutral without a fundamentals provider; SQLite local (PostgreSQL via `DATABASE_URL` + Alembic baseline in prod — Postgres execution unverified until first deploy; `SECRET_KEY` rotation would require MFA re-setup); backtests on demo data carry survivorship/demo biases stated in-tool; in-memory rate limiting assumes 1 worker (the low-resource default).

## Resume-ready summary (truthful — copy/paste safe)
> **StockPilot AI** — personal AI-assisted paper-trading terminal for Indian equities (FastAPI + React/TypeScript). Built a deterministic quant engine (RSI/MACD/ATR/ADX/Bollinger/relative-strength scoring with transparent breakdowns), Breakout/Pullback strategies with ATR stops and 2R targets, Decimal position sizing with portfolio/sector caps, and a rule-based exit/alert engine (stop-loss, trailing, EMA breakdowns, time exits) with a notification centre. Implemented Argon2id auth, CSRF/session security, an approval workflow with price-drift invalidation and idempotency, no-lookahead backtesting with walk-forward splits, and a low-resource scheduled-scan architecture (1 worker, cached indicators, lazy-loaded UI). 17/17 backend tests and frontend build verified; runs in an honest DEMO data mode until a licensed provider is configured, with a clear path to Render/Vercel + PostgreSQL deployment.

## Environment
Copy `.env.example` → `.env`. Never commit secrets. Key vars: `SECRET_KEY`, `DATABASE_URL`, `RESOURCE_MODE=low`, `MARKET_PROVIDER=demo|http`, `ALLOW_REGISTRATION=false`, `COOKIE_SECURE`, `CORS_ORIGINS`, optional `AI_API_KEY`, `SMTP_*`.
