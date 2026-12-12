# Security

Implemented and verified by tests/code inspection:
- **Passwords:** Argon2id (`argon2-cffi`), min 10 chars, transparent rehash on login.
- **Sessions:** opaque random token, SHA-256 hash stored server-side (`sessions`), 7-day expiry, HttpOnly + SameSite=Lax cookie (`Secure` when `COOKIE_SECURE=true` in production), logout revokes server-side.
- **CSRF:** per-session token required (`X-CSRF-Token`) on every mutating authenticated endpoint; also set as a readable cookie for the SPA.
- **Authorisation:** server-side session required on all data endpoints; per-user scoping on portfolios/proposals/notifications/settings.
- **Registration:** disabled by default (`ALLOW_REGISTRATION=false`); first-ever owner may bootstrap via the login screen (no users exist) or `python -m app.manage create-owner`. After an owner exists, public registration returns 403.
- **Rate limiting:** 5 failed logins/min/IP (in-memory; single-worker deployment assumption documented).
- **Validation:** Pydantic schemas + capital range validation; SQLAlchemy parameterised queries only (no string SQL).
- **Headers:** CSP `default-src 'self'`, nosniff, DENY framing, no-referrer, Permissions-Policy; HSTS in production.
- **CORS:** explicit allowlist from `CORS_ORIGINS`, credentials on, no wildcard.
- **Secrets:** env-only; `.env.example` contains placeholders; nothing secret in frontend bundles (verified: frontend only reads `VITE_API_BASE_URL`).
- **Audit log:** logins, registration, capital changes, scans, backtests, proposal create/approve/reject/execute, kill-switch toggles.
- **Kill switch:** global, owner-toggleable (Risk page); blocks proposal creation/approval with 403 and banners in UI.
- **Idempotency:** unique key per execution; replay returns the original transaction instead of double-executing.
- **No real-money endpoints** exist in this version.

Checked during build: `npm audit` (see README for current counts — dev-dependency advisories), Python dependency pin (SQLAlchemy==2.0.36; newer Windows builds were blocked by Application Control on the dev machine), production build succeeds.

MFA (implemented and tested):
- **TOTP MFA (RFC 6238)** via any standard authenticator app: setup stores a *pending* secret, enabling requires a valid 6-digit code. The TOTP secret is **encrypted at rest** (encrypt-then-MAC keyed from `SECRET_KEY`) in `users.totp_secret_enc`; login with MFA enabled returns a 5-minute HMAC-signed challenge instead of a session until `/api/auth/mfa/verify` succeeds. **Backup codes:** 8 single-use codes generated on enable, stored as SHA-256 hashes, consumed on use. Disable requires password + valid code. All events audit-logged. **Caveat:** if `SECRET_KEY` is rotated, stored TOTP secrets become undecryptable — users must disable/re-setup MFA (backup codes are hashes and remain usable only to disable... in practice: keep `SECRET_KEY` stable, or reset MFA via DB).

Known limitations / next steps (not claimed as done):
- In-memory rate limiting/login cache assume 1 worker (matches low-resource default); move to DB/Redis only if scaled.
- SQLite is the local default; production should use managed PostgreSQL (`DATABASE_URL`, psycopg driver). Alembic baseline migration is bundled (`cd backend && alembic upgrade head` — verified against SQLite; Postgres execution on Render is unverified until deploy). `create_all` remains as a local-dev convenience.
- Backups: rely on managed-DB backups in production; for local SQLite copy the `.db` file (documented in README).
- Argon2id parameters are fixed secure defaults; no per-deployment tuning UI.
