# Architecture

```mermaid
flowchart LR
  UI[React+Vite+TS frontend<br/>lazy pages, TradingView Lightweight Charts] -->|HTTPS/JSON + HttpOnly session cookie + CSRF| API[FastAPI backend, 1 worker in low-resource mode]
  API --> ENG[Deterministic quant engine<br/>indicators · scoring · BREAKOUT/PULLBACK · sizing · exits]
  API --> BT[Backtest engine<br/>no look-ahead, next-open entry]
  API --> AI[AI explanation only<br/>template fallback; cannot change signals]
  API --> DB[(SQLAlchemy<br/>SQLite local / PostgreSQL prod)]
  API -->|provider adapter| MKT[Market provider<br/>DEMO_SYNTHETIC or configured HTTP provider]
  API --> NOT[Notification centre<br/>in-app · browser · optional SMTP]
  ENG --> NOT
```

## Boundaries that matter
- **Quant engine decides, AI explains.** `backend/app/engine.py` is pure/deterministic (no network/DB/AI) and unit-tested.
- **Provider abstraction.** `providers.py`: `DemoProvider` (deterministic, always labelled `DEMO_SYNTHETIC`) and `HttpProvider` (configurable legitimate adapter: `GET /history`, `GET /quote`, `X-API-Key` from env). Failures raise `DATA UNAVAILABLE` — demo data is never silently substituted for a failed live feed.
- **Paper ledger only.** There is no real-money execution endpoint. Proposals → explicit approval → revalidation (price drift >1% invalidates, cash/risk/position limits, idempotency key) → paper `Transaction` + `Position` update.
- **Exit engine** (`evaluate_exits`) generates CRITICAL/HIGH/MEDIUM/LOW alerts from verified bars only; deduped in DB; delivered in-app (+browser/SMTP).

## Database schema (summary)
`users`, `sessions` (hashed tokens), `user_settings` (capital + strategy + alert prefs JSON), `global_settings` (kill switch), `positions`, `transactions` (unique idempotency key), `proposals`, `notifications` (dedup key), `audit_logs`, `watchlist`. Money sizing uses `Decimal`; prices stored as floats from provider bars and rounded at API boundaries (documented limitation — see README).

## Performance design (low-resource default)
Single uvicorn worker, sequential bounded scans (≤50 symbols/run in low mode), indicator cache keyed by (symbol, last-bar date), pagination everywhere, lazy frontend chunks, no Redis/Celery/Kafka, scheduler is one asyncio task (positions every 5 min in low mode, cancellable on shutdown). Backtests run only on explicit request.
