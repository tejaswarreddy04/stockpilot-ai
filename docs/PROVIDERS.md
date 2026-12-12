# Market data providers

StockPilot never relies on unofficial scraping as its production foundation and never presents synthetic data as live.

## Included
1. **DemoProvider (`MARKET_PROVIDER=demo`, default).** Deterministic seeded synthetic daily bars for the configured 72-symbol liquid NSE universe + Nifty 50/500 proxies. Every payload is labelled `DEMO_MODE / DEMO_SYNTHETIC` with the date. Purpose: local development, tests, and demonstrating the full workflow offline. It is **not** market data.
2. **HttpProvider (`MARKET_PROVIDER=http`).** Adapter for a legitimate provider service you control/have rights to. **Verified** against a local stub provider server (history parsing/sorting, quote + delay-note passthrough, bad-key → `ProviderUnavailable`, missing base URL → loud failure) — see `backend/tests/test_provider.py`. A *real* provider remains **WAITING FOR YOUR ACTION** (needs your contract/URL/key); use Market Data → “Test provider connection” in-app to probe your configured feed. Required endpoints:
   - `GET /history?symbol=RELIANCE&days=400` → `{"bars":[{"date":"2026-01-02","open":1,"high":1,"low":1,"close":1,"volume":123}]}`
   - `GET /quote?symbol=RELIANCE` → `{"price":1,"prev_close":1,"timestamp":"...","delay_note":"15-min delayed"}`
   - Header: `X-API-Key: $MARKET_PROVIDER_API_KEY`. Base URL: `MARKET_PROVIDER_BASE_URL`.
   Timeouts (10s), 2 retries with backoff, errors surface as `DATA UNAVAILABLE (503)` — never a silent demo fallback.

## Choosing a production provider (evaluate before buying)
Candidates people commonly license for Indian equities include EODHD, Twelve Data, Alpha Vantage, and NSE/BSE-authorised vendors via brokers/exchanges. For each, verify: (a) NSE/BSE coverage + historical depth ≥400 sessions, (b) delayed vs real-time entitlement and the exact delay you must display, (c) redistribution/display rights for your use, (d) rate limits vs the scan schedule (daily full scan; positions every 1–5 min only if entitled), (e) corporate-action adjustment policy, (f) fundamentals availability (StockPilot's fundamental score stays neutral until a fundamentals feed is wired). Document the chosen provider's delay in its `delay_note` so alerts show true freshness.

## Universe honesty
The bundled universe is a curated liquid list, not every NSE/BSE listing. Expand `UNIVERSE_MAP` only with symbols your provider actually serves; unknown symbols return 404 rather than fabricated data.
