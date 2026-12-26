# Tender Intelligence — Backend Architecture Documentation

The backend (`c:\tender\backend`) is a **modular monolith built with FastAPI + SQLAlchemy 2.0 + PostgreSQL (pgvector + FTS + Row Level Security)**.

---

## 1. High-Level Architecture

```mermaid
flowchart TD
    Client["Next.js Frontend / API Clients"] --> Main["app/main.py (FastAPI + CORS + Middleware)"]
    Main --> API["app/api/v1/ (Router Aggregation, DI, Health)"]
    API --> Core["app/core/ (Config, JWT Auth, Rate Limit, Security)"]
    API --> Modules["app/modules/ (10 Domain Feature Modules)"]
    Modules --> Domain["app/domain/models.py (Pure Python Dataclasses)"]
    Modules --> Infra["app/infrastructure/ (Embeddings, Job Queue)"]
    Modules --> Shared["app/shared/ (Postgres/RLS, Resend Email, Object Storage)"]
    Workers["app/workers/ (PDF Worker + Scheduled Portal Sync)"] --> Modules
    Workers --> Shared
    Shared --> DB[("PostgreSQL + pgvector + FTS + FORCE RLS")]
```

---

## 2. Layer-by-Layer Responsibilities

| Layer | Path | What it does |
|---|---|---|
| **Entrypoint** | `app/main.py` | Creates the FastAPI app, registers CORS, exception handlers, lifecycle hooks, and mounts `/api/v1`. |
| **API Shell** | `app/api/v1/` | Aggregates all module routers (`router.py`), wires dependency injection (`deps.py`), exposes `/health`, and maps domain records to response schemas (`helpers.py`). |
| **Core** | `app/core/` | Environment settings via Pydantic (`config.py`), JWT + password hashing + refresh tokens (`auth.py`), rate limiting (`rate_limit.py`), SSRF/security helpers (`security.py`), and structured logging (`logging.py`). |
| **Domain** | `app/domain/models.py` | Pure `@dataclass(slots=True)` records (`TenderRecord`, `OrganizationRecord`, `UserRecord`, `DocumentRecord`, `BidPacketRecord`, etc.) decoupled from SQLAlchemy ORM. |
| **Infrastructure** | `app/infrastructure/` | External AI embeddings (`ai/embeddings.py` — Gemini / local multilingual-e5) and background job queue repository (`queue/job_repository.py`). |
| **Shared** | `app/shared/` | PostgreSQL engine, sessions & RLS tenant context setter (`database/base.py`), SQLAlchemy ORM tables (`database/models.py`), Resend transactional email client (`email/resend_client.py`), and Supabase/local object storage (`storage/object_store.py`). |
| **Modules** | `app/modules/` | Self-contained vertical feature slices (each owns its `router.py`, `schemas.py`, `repository.py`, and domain services). |
| **Workers** | `app/workers/` | Asynchronous background processing: leased PDF parsing/chunking/embedding (`document_worker.py`) and scheduled portal URL syncing (`scheduler.py`). |
| **Migrations** | `alembic/versions/` | 13 sequential Alembic migrations (`0001_linked_core` → `0013_procurement_rules`) covering core tables, pgvector, FTS, RLS policies, auth lockout/OTP, processing jobs, and procurement rules. |

---

## 3. Feature Modules (`app/modules/`)

| Module | Purpose | Key Files |
|---|---|---|
| **`auth`** | Registration, password login with 3-attempt/15-min lockout, 6-digit email OTP verification & resend, JWT access + rotating refresh tokens, password reset via Resend email. | `router.py`, `repository.py`, `schemas.py` |
| **`organizations`** | Company Compliance Vault (`GST`, `PAN`, `Udyam`, turnover, max EMD, preferred states, sectors, certifications, past projects). | `router.py`, `repository.py`, `schemas.py` |
| **`categories`** | DB-backed `category_master` taxonomy and classification keywords. | `router.py`, `repository.py`, `schemas.py` |
| **`tenders`** | Single (`POST /tenders`) and bulk (`POST /tenders/bulk`, up to 500 items) idempotent upserts, cursor-paginated discovery with filters (`category`, `portal_slug`, `status`, `q`, `max_emd`, `msme_exempt`), action queue, bid decisions, version diffs, and real portal crawling (`sync-live-portals`). | `router.py`, `repository.py`, `schemas.py`, `live_portal_feed.py`, `demo_seed.py` |
| **`documents`** | PDF upload, streaming storage, OCR (`ocr.py`), clause/requirement parsing (`parser.py`), chunking (`chunker.py`), pgvector indexing (`indexer.py`), and index repair (`repair_index.py`). | `router.py`, `repository.py`, `schemas.py`, `parser.py`, `chunker.py`, `ocr.py`, `indexer.py` |
| **`eligibility`** | Keyword-based tender categorizer, URL/reference normalization, cursor encoding, and Organization-vs-Tender eligibility scoring. | `categorizer.py`, `rules.py`, `service.py` |
| **`ask_ai`** | **Hybrid CAG + RAG compliance agent** combining per-org cached CAG context (Vault + up to 50 tender summaries) with pgvector/FTS hybrid search, guardrails, procurement policy rules, and multi-provider LLM fallback (Groq → Gemini → Extractive). | `router.py`, `cag_context.py`, `orchestrator.py`, `guardrails.py`, `prompts.py`, `llm_gateway.py`, `policy_rules.py`, `vector_repository.py`, `schemas.py` |
| **`bid_management`** | Generates compliance checklists and pre-filled bid packets exported as PDF or DOCX. | `router.py`, `repository.py`, `bid_builder.py`, `document_export.py`, `schemas.py` |
| **`alerts`** | Deadline/corrigendum alerts, company certificates, bid decisions, and saved searches. | `router.py`, `schemas.py`, `workflow_repository.py`, `workflow_schemas.py` |
| **`analytics`** | SQL aggregations for Dashboard/Analytics (`by_category`, `by_budget_bracket`, `by_portal`, `closing_within_7_days`, `msme_exempt_count`) and personalized tender suggestions. | `repository.py` |
| **`websites`** | Tracked portal URLs (`website_links`), SSRF-safe HTTP connectors (`connectors/base.py`, `portal_bs4.py`, `registry.py`), crawl jobs, and atomic `is_current` index swaps when pages change. | `router.py`, `ingestion_router.py`, `sync_service.py`, `ingestion_service.py`, `repository.py` |

---

## 4. End-to-End Request Flows

### A. Authentication & Email OTP Flow
1. `POST /api/v1/auth/login` checks `locked_until` and verifies bcrypt/argon2 password hash.
2. On 3 consecutive failures, account locks for 15 minutes (`423 Locked` + `Retry-After`).
3. On valid password, creates hashed 6-digit OTP challenge and emails it via `ResendEmailService`.
4. `POST /api/v1/auth/verify-otp` validates OTP and issues a short-lived **JWT access token (15 min)** + rotating **refresh token (30 days)**.
5. `POST /api/v1/auth/forgot-password` generates a single-use 30-min reset token and emails it via Resend (never leaking whether the email exists, and omitting `reset_token` from JSON in production).

### B. Tender Import Flow (Single & Bulk)
1. `POST /api/v1/tenders` or `POST /api/v1/tenders/bulk` authenticates `auth.organization_id`.
2. `_upsert_single_tender(...)` canonicalizes URLs, normalizes reference numbers, classifies category from `category_master` keywords, upserts on `(organization_id, portal_slug, reference_number)`, and logs an `activity_logs` row.
3. Calls `invalidate_org_cag_cache(auth.organization_id)` so new tenders appear immediately in Ask AI.

### C. PDF Ingestion & Indexing Flow
1. Upload hits `POST /api/v1/documents/analyze-upload` (or `/upload` + `/finalize` for large files).
2. File is saved to Supabase Storage / local storage and a `processing_jobs` row is queued.
3. `parser.py` / `ocr.py` extracts text per page → `chunker.py` splits clauses → `embeddings.py` generates 768-dim vectors → `indexer.py` writes `document_chunks` with `content_tsv` (FTS) + `embedding` (HNSW pgvector).
4. New versions activate atomically (`is_current = true`) so old corrigenda never pollute active search results.

### D. Hybrid CAG + RAG Ask AI Flow (`POST /api/v1/rag/query`)
```mermaid
sequenceDiagram
    participant U as Frontend (AskAiView)
    participant G as Guardrails (guardrails.py)
    participant C as CAG Cache (cag_context.py)
    participant V as pgvector + FTS (vector_repository.py)
    participant L as LLM Gateway (Groq/Gemini/Extractive)

    U->>G: Question + category/portal/tender filters
    G-->>U: Block if injection, off-topic, or cross-org request
    G->>C: Fetch OrgCagSnapshot (TTL 5m, strictly org_id keyed)
    C-->>G: Own Company Vault + up to 50 matching Tender Records
    opt Clause-level PDF query (not pure catalog_qa)
        G->>V: hybrid_search_rrf (strict WHERE organization_id = ...)
        V-->>G: Top matching PDF chunks
    end
    G->>L: Synthesize structured JSON (strict evidence tags)
    L->>G: Fail-closed citation & numeric claim verifier
    G-->>U: Answer + source_type badges + retrieval_mode (cag/rag/hybrid)
```

---

## 5. Multi-Tenant Security Model
- Every org-owned table enforces **PostgreSQL `FORCE ROW LEVEL SECURITY`**, reading `request.jwt.claim.organization_id` set per request by `set_organization_context(session, org_id)`.
- All repositories also explicitly filter by `organization_id` (defense in depth).
- The **CAG cache** (`CagContextCache`) is strictly partitioned by `organization_id` UUID — never shared across tenants.
- `check_input_guardrails` blocks prompt injection, off-topic abuse, secret/PII leaks, and cross-org queries (`cross_org_blocked`).
- `verify_grounded_output` is **fail-closed**: every citation must match a retrieved source inside `auth.organization_id`, and ungrounded numeric figures are rejected.

---

## 6. Local Setup & Verification Commands
```powershell
cd c:\tender\backend

# Create virtualenv & install dependencies
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"

# Apply database migrations
.\.venv\Scripts\alembic upgrade head

# Run API server
.\.venv\Scripts\uvicorn app.main:app --reload --port 8000

# Run tests, lint & typecheck
.\.venv\Scripts\pytest -v
.\.venv\Scripts\ruff check .
.\.venv\Scripts\mypy app
```
