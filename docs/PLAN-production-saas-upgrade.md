# Plan: Incremental Production SaaS Upgrade (`PLAN-production-saas-upgrade.md`)

> **Mode:** Planning Only (no code changes yet).  
> **Project Type:** `BACKEND` + `WEB` + `INFRA` (Modular Monolith + Async Background Worker + Supabase + Managed AI APIs)  
> **Core Decision:** Upgrade the existing working repository incrementally — **do not rebuild**, keep custom auth + persistent 3-attempt lockout + Resend 6-digit OTP, and move PDF processing off the FastAPI request cycle.

---

## 1. Verified Repo Status vs. Checklist

| Area | Current Status | Notes |
| --- | --- | --- |
| Modular monolith layering | **DONE** | `backend/app/{api/v1,core,services,repositories,workers,rag,agents,storage,domain}`. |
| Organization-level PostgreSQL RLS | **DONE (core)** | `0002_rls_policies.py`, `0010_password_reset_tokens.py`, `0011_auth_lockout_and_email_otp.py`. *(Multi-user RBAC `organization_members` planned in Phase 5.)* |
| Transactional version activation & SHA-256 dedup | **DONE** | `create_parsing_version` -> batched insert -> `activate_version` (`is_current = true`). |
| Hybrid RAG + RRF + Guardrails | **DONE** | Cosine floor, clause reranker, intent router, PII/XML/injection guards, quote/numeric verifier. *(Expand `eval_rag.py` beyond 6 cases in Phase 4.)* |
| Custom Auth + Lockout + Resend OTP | **DONE** | **Keep as-is** (do not rewrite to Supabase Auth unless SSO/OAuth is required later). |
| Direct signed PDF upload | **PARTIAL** | `POST /api/v1/documents/upload-url` exists; missing `POST /api/v1/documents/finalize` & frontend direct `PUT`. |
| Durable queue + worker + crash recovery | **MISSING** | Highest-value next milestone (Phase 2). |
| LLM gateway circuit breaker | **PARTIAL** | Fallback chain (`Gemini -> Groq -> Extractive`) exists; lacks per-provider circuit breaker & retry policy. |
| Versioned `procurement_rules` table | **MISSING** | Rules currently live as Python constants in `app/agents/policy_rules.py`. |
| CI/CD + `/health/ready` + Sentry | **MISSING** | No `.github/workflows/`, no readiness endpoint, no Sentry hook. |

---

## 2. Target Production Architecture

```text
React + Vite PWA
   │
   ├── 1) Direct PDF Upload ──► POST /documents/upload-url ──► PUT Supabase Private Bucket
   │                            └── POST /documents/finalize ──► `processing_jobs` (202 Accepted)
   │
   └── 2) API / Q&A Traffic ──► Render FastAPI Web Service (lightweight API only)
                                  ├── Rate Limiter (Token Bucket -> optional Upstash Redis)
                                  ├── Custom Auth + OTP + RLS (`organization_id`)
                                  ├── /api/v1/health (liveness) & /api/v1/health/ready (readiness)
                                  └── RAG Orchestrator ──► Hybrid Search (pgvector + FTS)
                                                           └── LLM Gateway (Gemini / Groq / Extractive)

Separate Render Background Worker (`python -m app.workers.document_worker`)
   ├── Claims jobs via `SELECT ... FOR UPDATE SKIP LOCKED`
   ├── Maintains lease (`locked_by`, `heartbeat_at`, `lease_expires_at`)
   ├── Recovers crashed/expired `running` jobs automatically
   └── Parses PDF -> chunks -> `gemini-embedding-001` -> atomic `activate_version`
```

---

## 3. Core Design Refinements (Incorporated from Review)

### A. Worker Crash Recovery & Lease Schema (`processing_jobs`, Migration `0012`)
Prevents stuck `running` jobs if Render restarts or kills a worker mid-PDF:
- **Identity & Ownership:** `id`, `organization_id`, `document_id`, `document_version_id`, `job_type`, `idempotency_key` (unique per org).
- **Separate Lifecycle vs. UI Progress:**
  - `job_status`: `queued | running | succeeded | failed | dead_letter`
  - `progress_stage`: `uploaded | parsing | chunking | embedding | indexing | completed`
  - `progress_percent`: `0..100`
- **Lease & Crash Recovery:**
  - `locked_by` (worker hostname/PID/UUID)
  - `locked_at` (claim timestamp)
  - `heartbeat_at` (updated after each page/chunk batch)
  - `lease_expires_at` (`now + lease_seconds`, e.g. 120s)
  - Recovery sweep reclaims rows where `job_status = 'running' AND lease_expires_at < now()` (incrementing `attempt_count`; moves to `dead_letter` once `attempt_count >= max_attempts`).
- **Retry & Error Tracking:** `attempt_count`, `max_attempts` (default `3`), `next_run_at`, `last_error`, `created_at`, `updated_at`.

### B. Hardened Direct PDF Upload Sequence
1. `POST /api/v1/documents/upload-url` authorizes `organization_id` and returns a short-lived, object-scoped signed upload URL + upload token.
2. Frontend `PUT`s PDF bytes directly to **Supabase Private Storage** (zero 500 MB buffering on FastAPI).
3. `POST /api/v1/documents/finalize` (idempotent on `idempotency_key` / `sha256`):
   - Verifies the organization owns the object path prefix (`{organization_id}/{tender_id}/...`).
   - Validates actual stored file size, `%PDF-` header magic bytes, and server-verified SHA-256.
   - Deduplicates if already indexed; otherwise creates `DocumentVersion` + `processing_jobs` row (`job_status='queued'`, `progress_stage='uploaded'`) and returns **`202 Accepted`** with `{ job_id, job_status, progress_stage }`.
4. Worker downloads PDF, updates `progress_stage` & `heartbeat_at`, indexes chunks, and activates version atomically.
5. Frontend polls `GET /api/v1/documents/jobs/{job_id}`.

### C. LLM Gateway (`backend/app/agents/llm_gateway.py`)
Per-provider wrapper (`Gemini`, `Groq`) + `ExtractiveFallbackProvider`:
- Independent circuit-breaker state per provider (`closed -> open -> half_open`; opens after **3 consecutive failures** for **60s**).
- Bounded timeout, transient-only retries (`429`, `502`, `503`), honoring provider `Retry-After` headers.
- Total generation time budget cap across the chain.
- Logs provider latency, failure count, and fallback frequency.
- *Latency clarification:* `< 50 ms` fail-over applies when a circuit is **already open**; a newly failing call depends on its timeout setting.

### D. Versioned `procurement_rules` Table (Migration `0013`)
Columns: `id`, `rule_code` (unique per version), `rule_title`, `rule_text`, `category` (`GFR | MSME | OTHER`), `effective_from`, `effective_to`, `source_url`, `source_version`, `is_active`, `created_at`, `updated_at` — so RAG can trace which rule version applied to a tender.

### E. Operational Monitoring & Probes
- `GET /api/v1/health` — **liveness** (fast check: process alive).
- `GET /api/v1/health/ready` — **readiness** (DB ping + required config checks).
- Optional Sentry initialization (`SENTRY_DSN`) + structured metrics logged for: API latency, PDF processing duration, queue wait time, worker restart/reclaim count, embedding failures, Gemini/Groq fallback rate, RAG abstention rate, DB errors, and dead-letter jobs.

---

## 4. Revised 5-Phase Implementation Order

### Phase 1: CI/CD + Health Checks + Sentry Foundation
- **Task 1.1 (`.github/workflows/ci.yml`):** Run `ruff check .`, `mypy app scripts`, `pytest -v`, `python -m scripts.eval_rag`, and frontend `npm run build` on push/PR to `main`.
- **Task 1.2 (`health.py` + optional Sentry):** Add `GET /api/v1/health/ready` (distinct from `/health` liveness) and conditional `sentry_sdk` init via `SENTRY_DSN`.

### Phase 2: Durable Queue + Worker + Crash Recovery *(Next Core Milestone)*
- **Task 2.1 (`0012_processing_jobs.py` + ORM/Repo):** Create `public.processing_jobs` with lease/heartbeat, `job_status`, `progress_stage`, `progress_percent`, RLS, and `FOR UPDATE SKIP LOCKED` claim + expired-lease recovery queries.
- **Task 2.2 (`backend/app/workers/document_worker.py`):** Implement worker loop with heartbeat renewal, stage updates (`parsing -> chunking -> embedding -> indexing -> completed`), exponential backoff retry (`max_attempts=3`), `dead_letter` transition, and expired-lease crash recovery sweep.
- **Task 2.3 (Integration tests):** Test `queued -> running -> succeeded`, retry backoff, `dead_letter`, idempotency, and crashed-worker lease reclaim.

### Phase 3: Direct Signed Upload Finalization + Frontend Progress
- **Task 3.1 (`POST /api/v1/documents/finalize` & `GET /api/v1/documents/jobs/{job_id}`):** Verify org ownership, object existence, size, `%PDF-` magic bytes, and SHA-256; idempotently enqueue `processing_jobs` and return `202 Accepted`.
- **Task 3.2 (Frontend Upload UI in `src/` & `frontend/src/`):** Call `/upload-url` -> direct `PUT` to Supabase Storage -> `/finalize` -> poll `/documents/jobs/{job_id}` displaying `progress_stage` and `progress_percent`.

### Phase 4: LLM Gateway, Versioned Rules & Expanded RAG Evaluation
- **Task 4.1 (`backend/app/agents/llm_gateway.py`):** Per-provider circuit breaker, transient-only retry, `Retry-After`, total time budget, and telemetry.
- **Task 4.2 (`0013_procurement_rules.py`):** Seed versioned `public.procurement_rules` and wire `policy_rules.py` to query active effective dates with safe fallback.
- **Task 4.3 (Expand `backend/scripts/eval_rag.py`):** Grow from 6 cases to 25+ cases covering wrong-answer traps, missing evidence, cross-org isolation, prompt injections, scanned PDFs, and numerical claims.

### Phase 5: Scale-Ready Distributed Limiting & Multi-User RBAC *(Optional)*
- **Task 5.1 (`RateLimiterProtocol` + Upstash Redis):** Enable via `UPSTASH_REDIS_REST_URL` / `UPSTASH_REDIS_REST_TOKEN` when running `>= 2` API instances.
- **Task 5.2 (`organization_members`):** Support multiple users & roles (`owner | admin | reviewer | viewer`) per organization.
- **Task 5.3 (`render.yaml` Worker Process):** Provision paid Render Web Service + Background Worker.

---

## 5. Phase X: Final Verification Checklist

- [ ] GitHub Actions CI green (`ruff`, `mypy`, `pytest`, `eval_rag`, frontend builds)
- [ ] `GET /api/v1/health` (liveness) & `GET /api/v1/health/ready` (readiness) return `200 OK`
- [ ] Migrations `0012_processing_jobs` & `0013_procurement_rules` applied cleanly on Supabase
- [ ] Worker crash-recovery test reclaims an expired `running` lease and completes without re-upload
- [ ] Direct upload (`upload-url -> PUT -> finalize -> worker -> indexed`) passes end-to-end
- [ ] Circuit-breaker unit tests confirm open-circuit fast-fail (< 50 ms) and `Retry-After` respect
- [ ] Expanded `eval_rag.py` (25+ cases) passes with **0%** ungrounded citations/numbers
