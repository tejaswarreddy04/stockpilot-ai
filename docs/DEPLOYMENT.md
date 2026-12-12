# Deployment

## Current status (verified live)
- GitHub: https://github.com/tejaswarreddy04/stockpilot-ai (pushed via SSH key registered on the account; Vercel GitHub App scoped to this repo only)
- Backend: https://stockpilot-api-eorv.onrender.com (Render Blueprint from `render.yaml`, branch `master`, free plan — sleeps when idle). `/api/health` returns ok with DEMO MODE labelling. `DATABASE_URL` wired from managed Postgres `stockpilot-db`; owner bootstrapped in production during verification — change the password and enable MFA (Security page).
- Frontend: https://stockpilot-ai-xi.vercel.app (Vercel project importing `frontend/`, `frontend/vercel.json` provides build + `/api` rewrite to the Render URL; root `vercel.json` mirrors this for root-level imports)
- CORS: `CORS_ORIGINS=https://stockpilot-ai-xi.vercel.app,http://localhost:5173,http://127.0.0.1:5173` set on Render (browser traffic is same-origin via the rewrite, so this is belt-and-braces).
- Migrations: Alembic baseline (`0001`) verified on SQLite locally. On Postgres the schema was created by `create_all` at boot and verified functionally (register/login/dashboard/scanner persist). `alembic stamp head` on the real Postgres is still pending: Render Shell requires a paid plan (not purchased), or run it via the database's External Database URL yourself: `DATABASE_URL=<external-url> alembic upgrade head` would conflict with existing tables — use `alembic stamp head` instead, since baseline DDL already matches.

The original runbook follows for redeploys / fresh environments.

## Local (Windows, verified during build)
```
.\start.ps1     # creates backend\.venv, installs deps, starts backend :8000 (1 worker) + frontend :5173
.\stop.ps1      # stops both
```
Manual: `cd backend && python -m venv .venv && .\.venv\Scripts\python.exe -m pip install -r requirements.txt && .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000` and `cd frontend && npm.cmd install && npm.cmd run dev`. First run: create the owner in the login screen (registration open only while no users exist) or `python -m app.manage create-owner you@email.com`. API docs: http://127.0.0.1:8000/api/docs · Health: /api/health.

## Backend — Render (config prepared in render.yaml)
1. Create a Render account; New → Blueprint from this repo (uses `render.yaml`) or Web Service with `backend/Dockerfile`.
2. The blueprint wires `DATABASE_URL` from the created PostgreSQL database automatically (`fromDatabase`). Set `SECRET_KEY` (random ≥32 chars — **keep it stable for the life of the deployment**, MFA secrets are encrypted with it), `ENVIRONMENT=production`, `COOKIE_SECURE=true`, `CORS_ORIGINS=<your frontend origin>`, `RESOURCE_MODE=low`. Optional: `MARKET_PROVIDER_BASE_URL`/`MARKET_PROVIDER_API_KEY`/`AI_API_KEY` (sync:false prompts).
3. Run database migrations once (Render Shell or a one-off job with backend code + env): `cd backend && alembic upgrade head`. Verify with `alembic current` → `0001 (head)`. (The app also `create_all`s on boot if tables are absent, but migrations are the production path.)
4. Health check `/api/health`. Free tier sleeps — acceptable for a demo; expect cold starts. After login, use **Market Data → Test provider connection** to probe the configured feed, and **Security → MFA setup** to enable TOTP on the owner account before sharing the URL with anyone.
   Note: do **not** set `ALLOW_REGISTRATION=true` in production. Create the owner via CLI against the deployed DB or temporarily during first boot only, then turn it off. (`python -m app.manage create-owner` needs DB access — e.g. via a Render shell/job.)

## Frontend — Vercel (vercel.json prepared)
1. Import the repo on Vercel (Root Directory = repo root; `vercel.json` builds `frontend/`).
2. **Replace** the rewrite destination `REPLACE-WITH-YOUR-BACKEND.onrender.com` with your Render backend host. The rewrite keeps `/api` same-origin so HttpOnly session cookies work without cross-site cookie changes.
   (Alternative: set `VITE_API_BASE_URL` to the backend origin and relax cookie SameSite — not recommended without reviewing CORS/cookies.)
3. Verify: load the site (HTTPS), log in, dashboard shows provider mode correctly (DEMO until a live provider is configured).

## You must provide to deploy for real
- Render + Vercel (or equivalent) account access / git push rights.
- Managed PostgreSQL + a strong `SECRET_KEY`.
- (Optional, for live data) a legitimate market-data provider contract + base URL/API key — see PROVIDERS.md. Without it the deployed app honestly runs in DEMO MODE.
- (Optional) SMTP credentials for CRITICAL email alerts; (optional) an AI API key for AI-worded explanations (deterministic template otherwise).
- Your frontend/backend hostnames for `CORS_ORIGINS` and the Vercel rewrite.

## After deploying — verification checklist (do not skip)
`GET /api/health` 200 · login works over HTTPS · dashboard loads with correct DEMO/live labelling · run a scanner scan · open a stock (chart renders) · create+approve a paper proposal · check Portfolio/History updated · evaluate alerts · check logs for errors/tracebacks.

## Alternative single-origin deployment
Build the frontend (`npm run build` in `frontend/`) and serve `frontend/dist` from any static host or a reverse proxy in front of the backend; keep `/api` proxied to the backend. This avoids cross-origin cookies entirely.
