# Plan: Auth 3-Attempt Lockout (15 Min) & Resend Email OTP Verification

> **Mode:** Planning Only (no code changes yet).  
> **Project Type:** `WEB` + `BACKEND` Full-Stack Feature (FastAPI + PostgreSQL/Alembic + Resend + React/Vite)  
> **Orchestration:** `database-architect` -> `backend-specialist` -> `frontend-specialist` -> `security-auditor` -> `test-engineer`

---

## 1. Overview & End-to-End Flow

Add two coordinated security layers to authentication across backend, database, and both frontend UIs (`src/` and `frontend/`):

1. **Persistent 3-Attempt Login / OTP Lockout (15 Minutes):**
   - Stored in PostgreSQL (`users.failed_login_attempts`, `users.locked_until`) so lockouts survive Render container sleeps and restarts.
   - **3 failed attempts** (wrong password OR wrong OTP) lock the user for **15 minutes** (`423 Locked` + `Retry-After` header + `retry_after_seconds` in JSON).
   - Attempts 1 and 2 return `401` with remaining attempts (`"2 attempts remaining"`, `"1 attempt remaining"`).
   - Successful OTP verification resets `failed_login_attempts = 0` and clears `locked_until`.
2. **Resend Email 6-Digit OTP on Login & Session-Expired Re-Login:**
   - Initial `POST /api/v1/auth/register` continues issuing tokens directly so onboarding stays frictionless.
   - `POST /api/v1/auth/login` verifies password & lockout, creates a hashed 6-digit OTP (`10 min` expiry, single-use) in `public.email_otp_challenges`, sends the email via **Resend (`POST https://api.resend.com/emails`)**, and returns `{"status": "otp_required", "challenge_id": "...", "masked_email": "...", "expires_in_minutes": 10}`.
   - `POST /api/v1/auth/verify-otp` validates the 6-digit code, resets failure counters, revokes stale challenge, and issues `AuthTokenResponse` (`access_token`, `refresh_token`, `user`).
   - `POST /api/v1/auth/resend-otp` enforces a 30s resend cooldown and sends a fresh 6-digit code.
   - When an existing user's access + refresh tokens expire, both frontends clear the session with a `"Session expired — sign in and verify via email OTP"` message, forcing a fresh password + OTP check.

```text
User Submits Email + Password (or Session Expired -> Re-Login)
  │
  ▼  POST /api/v1/auth/login
  ├── Check `locked_until > now` ──(yes)──► 423 Locked (15-min countdown / Retry-After)
  ├── Check password ──(wrong)──► increment `failed_login_attempts`
  │     └── attempts >= 3 ──► set `locked_until = now + 15m` ──► 423 Locked
  │     └── attempts < 3  ──► 401 Invalid password (N attempts remaining)
  │
  └── Password OK ──► Generate 6-digit OTP (SHA-256 hash in `email_otp_challenges`)
        └── Send via Resend (`onboarding@resend.dev`) ──► 200 { status: "otp_required", challenge_id }
              │
              ▼  POST /api/v1/auth/verify-otp { challenge_id, otp_code }
              ├── Wrong/expired OTP ──► increment user + challenge attempts (3rd fail = 15m lock)
              └── Valid OTP ──► reset counters, mark `used_at`, issue JWT + refresh_token
```

> **Important Resend Note:** You added `RESEND_API=...` in `backend/.env` (line 36). Settings will accept both `RESEND_API_KEY` and `RESEND_API`, defaulting `RESEND_FROM_EMAIL=onboarding@resend.dev`. Note that Resend restricts `onboarding@resend.dev` to sending only to your own verified Resend account email until a custom domain is verified in Resend; remember to also add `RESEND_API_KEY` (or `RESEND_API`) in Render Dashboard -> Environment.

---

## 2. Success Criteria

| Metric / Behavior | Verification Target |
| --- | --- |
| 3 wrong passwords -> 15-min lock | 1st/2nd return `401` (`remaining_attempts`); 3rd & 4th return `423` with `Retry-After` ~900s |
| 3 wrong OTP codes -> 15-min lock | 3rd wrong OTP sets `users.locked_until = now + 15m` and returns `423` |
| Email OTP delivery via Resend | `POST /auth/login` triggers Resend API (`x-goog`/`Bearer` key) with 6-digit OTP |
| Expired-session re-login requires OTP | Expired refresh token clears session -> login screen -> requires OTP step |
| Lockout survives restart | State stored in Supabase Postgres (`0011_auth_lockout_and_email_otp.py`) |
| Both UIs updated & build cleanly | `npm run build` succeeds in both repo root (`src/`) and `frontend/` |

---

## 3. Tech Stack & Configuration

- **Database:** PostgreSQL + SQLAlchemy 2.0 + Alembic (`0011_auth_lockout_and_email_otp.py`)
- **OTP & Crypto:** Python `secrets.randbelow(1_000_000)` (`06d`), SHA-256 hashed via `hash_refresh_token` (`hmac.compare_digest` check)
- **Email Provider:** Resend REST API via `httpx.post` (reuses existing `httpx`, zero extra dependency bloat)
- **Config Additions (`backend/app/core/config.py`):**
  - `resend_api_key: str = ""` (with fallback alias reading `RESEND_API`)
  - `resend_from_email: str = "Tender Intelligence <onboarding@resend.dev>"`
  - `auth_max_failed_attempts: int = 3`
  - `auth_lockout_minutes: int = 15`
  - `auth_otp_expire_minutes: int = 10`
  - `auth_login_otp_required: bool = True`
- **Frontend:** React 19 + TypeScript + Vite (`src/` root UI and `frontend/src/` UI)

---

## 4. Planned File Structure

```text
backend/
├── alembic/versions/
│   └── 0011_auth_lockout_and_email_otp.py   # [NEW] users lockout cols + email_otp_challenges table
├── app/
│   ├── core/config.py                       # Resend + lockout (3 / 15m) + OTP TTL settings
│   ├── db/models.py                         # User lockout columns + EmailOtpChallenge ORM model
│   ├── domain/models.py                     # UserRecord lockout fields + EmailOtpChallengeRecord
│   ├── services/email_service.py            # [NEW] ResendEmailService + EmailServiceProtocol
│   ├── repositories/auth_repo.py            # Lockout tracking, OTP challenge create/verify/resend
│   ├── schemas/auth.py                      # LoginOtpChallengeResponse, VerifyOtpRequest, ResendOtpRequest
│   └── api/v1/
│       ├── deps.py                          # get_email_service dependency
│       └── auth.py                          # Update /login, add /verify-otp and /resend-otp
└── tests/
    ├── conftest.py                          # InMemoryAuthRepository lockout + OTP + StubEmailService
    └── integration/
        ├── test_auth_and_suggestions_api.py # Existing flow + OTP verification coverage
        └── test_auth_lockout_and_otp.py     # [NEW] 3-fail 15m lock, Resend mock, OTP expiry/reuse, re-login

src/ (root UI) & frontend/src/ (both updated identically):
├── types/api.ts                             # LoginResponse union (tokens | otp_required) + VerifyOtp types
├── lib/api-client.ts                        # verifyOtp(), resendOtp(), 423 retry_after error metadata, session-expired signal
├── app/App.tsx                              # Session-expired notice -> AuthPage re-login
└── features/auth/AuthPage.tsx               # 6-digit OTP step, 30s Resend button, 15m lockout countdown timer
```

---

## 5. Task Breakdown & Agent Assignments

### Phase 1: Database Schema & Resend Email Service (`database-architect` + `backend-specialist`)
- **Task 1.1 (Migration `0011_auth_lockout_and_email_otp.py` + ORM/Domain models):**
  - *INPUT -> OUTPUT -> VERIFY:* Add `failed_login_attempts`, `locked_until` on `users` and create `email_otp_challenges` table (`otp_hash`, `attempt_count`, `expires_at`, `used_at`) -> `alembic upgrade head` succeeds against Supabase Postgres.
- **Task 1.2 (`email_service.py` + `config.py` + `deps.py`):**
  - *INPUT -> OUTPUT -> VERIFY:* Implement `ResendEmailService` supporting `RESEND_API_KEY` / `RESEND_API`, `RESEND_FROM_EMAIL=onboarding@resend.dev`, returning clean error on HTTP >= 400 -> `respx` unit check verifies Resend JSON payload.

### Phase 2: Backend Auth Lockout & OTP Endpoints (`backend-specialist` + `security-auditor`)
- **Task 2.1 (`auth_repo.py` + `schemas/auth.py`):**
  - *INPUT -> OUTPUT -> VERIFY:* Implement `record_failed_login_attempt` (locks for 15 min on 3rd failure), `clear_login_failures`, `create_email_otp_challenge`, `verify_email_otp_challenge` (atomic single-use, locks for 15 min on 3rd wrong code), and `resend_email_otp_challenge` (30s cooldown) -> repository methods typecheck under `mypy --strict`.
- **Task 2.2 (`api/v1/auth.py`):**
  - *INPUT -> OUTPUT -> VERIFY:* Update `POST /auth/login` to enforce lockout (`423` + `Retry-After`) and return `otp_required` challenge via Resend; add `POST /auth/verify-otp` and `POST /auth/resend-otp` with token-bucket rate limits -> `POST /auth/login` + `/verify-otp` issues valid JWT.

### Phase 3: Frontend OTP & Lockout UI (`frontend-specialist`)
- **Task 3.1 (Root `src/` UI + `frontend/src/` UI):**
  - *INPUT -> OUTPUT -> VERIFY:* Update `types/api.ts`, `lib/api-client.ts` (preserve `retryAfterSeconds` on `423` + session-expired flag on refresh failure), `app/App.tsx`, and `features/auth/AuthPage.tsx` (6-digit OTP verification step, Resend cooldown button, live `MM:SS` 15-min lockout timer, `"Back to Sign In"`). -> Both `npm run build` commands pass cleanly.

### Phase 4: Integration Testing & Verification (`test-engineer` + `security-auditor`)
- **Task 4.1 (`conftest.py` + `test_auth_lockout_and_otp.py`):**
  - *INPUT -> OUTPUT -> VERIFY:* Test 3 failed passwords -> 15m lock (`423`), 3 failed OTPs -> 15m lock (`423`), Resend HTTP payload, OTP reuse rejection, expired OTP rejection, and expired refresh token re-login -> OTP flow.
- **Task 4.2 (Regression & Deployment Readiness):**
  - *INPUT -> OUTPUT -> VERIFY:* Run `ruff check .`, `mypy app scripts`, `pytest -v`, `alembic upgrade head`, and `npm run build` on both frontends.

---

## 6. Phase X: Final Verification Checklist

- [ ] `cd backend && .venv/bin/alembic upgrade head` applies `0011_auth_lockout_and_email_otp` on Supabase
- [ ] `cd backend && .venv/bin/ruff check .` passes (0 errors)
- [ ] `cd backend && .venv/bin/mypy app scripts` passes (`strict = true`, 0 issues)
- [ ] `cd backend && .venv/bin/pytest -v` passes all unit & integration tests
- [ ] `npm run build` passes in both repo root and `frontend/`
- [ ] `render.yaml` documents `RESEND_FROM_EMAIL` & `RESEND_API_KEY` reminder for Render Environment
