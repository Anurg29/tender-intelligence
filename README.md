# Tender Intelligence Platform

Multi-category procurement intelligence, RAG document search, and **Resume-Maker Bid Packet Builder** designed for **small business owners / MSMEs / citizens** as well as **partnerships and large enterprises**.

Built as a **Modular Monolith** with **FastAPI**, **SQLAlchemy 2.0**, **Alembic**, **BeautifulSoup4**, **PyMuPDF**, **python-docx**, and **Managed Supabase (PostgreSQL + pgvector + Object Storage)** — running **natively on macOS without Docker**.

---

## Key Capabilities

1. **All-Category MSME & Enterprise Tender Aggregation**
   - Standardized DB-backed catalog in `category_master` (`civil-construction`, `it-software`, `electrical-solar`, `housekeeping-manpower`, `medical-healthcare`, `office-supplies`, `transport-logistics`, `security-services`, `catering-hospitality`, `amc-maintenance`, `general`, plus custom admin-added categories & keywords).
   - Automatic extraction of tender category, Estimated Value (INR), EMD amount (INR), and MSME/Udyam EMD exemption signals.
   - Multi-criteria filtering (`category`, `state`, `msme_exempt`, `max_emd`, `max_value`, `status`, `portal_slug`) with keyset cursor pagination (`GET /api/v1/tenders`).
2. **4-Hour Background Website Sync & Atomic Index Swap**
   - Store tender/RFP URLs directly in PostgreSQL (`website_links`).
   - Background scheduler (`python -m app.workers.scheduler`) polls due links every 4 hours, computes SHA-256 content hashes, and when pages update (e.g., corrigenda), atomically flips old `document_versions` & `document_chunks` (`is_current = false`) and activates the new index (`is_current = true`).
3. **Large-PDF Upload (Up to 10,000+ Pages) via Object Storage + Batched pgvector Indexing**
   - **Raw PDF binaries never bloat PostgreSQL.** Large PDFs stream in 1 MB chunks to disk / **Supabase Storage** (`tender-documents` bucket, or local disk fallback in dev) and record a pointer in `documents.storage_path`.
   - Direct browser-to-storage signed upload URLs (`POST /api/v1/documents/upload-url`) avoid FastAPI RAM bottlenecks on 100 MB–500 MB+ files.
   - `pymupdf` parses page-by-page and `index_pdf_file_batched` chunks + embeds in memory-bounded batches (`batch_size=64`) into `document_chunks`.
4. **Hybrid RAG Architecture (`pgvector` HNSW + PostgreSQL FTS + RRF)**
   - Why `document_chunks` exists: splits multi-hundred/thousand-page PDFs into overlapping ~500-char segments with exact `page_number` and `section_path` coordinates for verifiable citations.
   - Each chunk carries both a 768-dim `intfloat/multilingual-e5-base` vector (`HNSW vector_cosine_ops`) and a generated `tsvector` (`GIN`), fused via Reciprocal Rank Fusion (`hybrid_search_rrf`).
   - `POST /api/v1/rag/query` returns tenant-authorized, current-version evidence with page/section citations. E5 query and passage prefixes are enforced separately; uploads never receive placeholder vectors.
   - PDF chunking preserves detected clause headings and sentence boundaries. Scanned/handwritten pages fail closed unless optional transformer OCR is enabled in a dedicated worker (`pip install '.[ocr]'`).
5. **Tender Document Checklist & Resume-Maker Bid Packet Builder (MSME → Enterprise)**
   - **Organization Company Vault (`organizations`):** Stores entity track (`organization_tier`: `msme`, `partnership`, `enterprise`), `gst_number`, `pan_number`, `udyam_number`, `annual_turnover_inr`, `certifications`, `past_projects` (completed work orders), and signatory details.
   - **Checklist Extractor:** Scans indexed `document_chunks` for required tender documents (GST, PAN, Udyam Exemption, EMD, CA Turnover, Past Work Orders, Board Resolution / Power of Attorney, ISO, Non-Blacklisting Undertaking), attaches **page citations**, and checks readiness against the Company Vault (`ready`, `exempt_msme`, `auto_generated`, or `missing`).
   - **Bid Packet Export (`.pdf` & `.docx`):** Generates formatted cover letters, MSME/Udyam EMD exemption declarations (or Enterprise EMD notes), capability resumes, work-order schedules, and undertakings ready for Word editing (`DOCX`) or print/submission (`PDF`).
6. **Multi-Tenant Security & Activity-Driven Suggestions**
   - `scrypt` password hashing + HS256 JWT auth (`/api/v1/auth/register`, `/login`, `/me`).
   - PostgreSQL Row Level Security (**RLS**) enforced across `organizations`, `users`, `portals`, `tenders`, `crawl_jobs`, `website_links`, `documents`, `document_versions`, `document_chunks`, `bid_packets`, and `activity_logs`.
   - Personalized ranking (`GET /api/v1/tenders/suggestions`) combining profile match (`business_categories`, `preferred_states`, `is_msme_registered`, `max_emd_inr`) and user activity signals (`activity_logs`).

---

## System Architecture

```
                         ┌─────────────────────────────────────┐
                         │      FastAPI Modular Monolith       │
                         │  /auth  /categories  /organizations │
                         │  /tenders  /documents  /bids        │
                         │  /ingestion  /websites              │
                         └──────┬───────────────────┬──────────┘
                                │                   │
           Streamed / Signed    │                   │  SQLAlchemy 2.0 (psycopg3)
           Multi-100MB PDFs     ▼                   ▼  + RLS org_id context
                ┌──────────────────────┐   ┌───────────────────────────────────┐
                │   Object Storage     │   │  Supabase PostgreSQL + pgvector   │
                │  (Supabase Storage / │   │                                   │
                │   Local Dev Fallback)│   │ • organizations (+ Company Vault) │
                │                      │   │ • users, activity_logs            │
                │ Stores raw 10k-page  │   │ • category_master (DB keywords)   │
                │ PDFs via storage_path│   │ • portals, tenders, crawl_jobs    │
                └──────────┬───────────┘   │ • website_links (4-hr sync queue) │
                           │               │ • documents -> document_versions  │
                           └──────────────►│   -> document_chunks (HNSW + GIN) │
                      Batched PyMuPDF      │ • bid_packets (Checklist + Drafts)│
                      page-by-page indexer └───────────────────────────────────┘
```

### Database Schema Hierarchy & Why It Is Split

| Layer / Table | Role | Key Links & Indexes |
|---|---|---|
| `organizations`, `users`, `activity_logs` | Multi-tenant identity, MSME/Enterprise Vault (`gst_number`, `udyam_number`, `past_projects`), and user engagement tracking | `users.organization_id -> organizations.id`; RLS checks `app_current_organization_id()` |
| `category_master` | Dynamic DB-stored tender sector rules and classification keywords (`slug`, `keywords[]`) | Read across all sessions; authenticated writes |
| `portals`, `tenders`, `crawl_jobs` | Permitted scraping sources, normalized tenders with INR value/EMD/MSME flags, idempotent crawl tracking | Unique `(organization_id, tender_url)` and `(organization_id, portal_slug, reference_number)` |
| `website_links` | Target tender/doc URLs polled on a 4-hour schedule (`sync_interval_hours`, `next_fetch_at`, `last_content_hash`) | Links to `tenders.id` & `portals.id` |
| `documents` → `document_versions` → `document_chunks` | 3-stage document pipeline: pointer (`storage_path` + `sha256` dedup), version state (`is_current`), searchable 500-char chunks with `Vector(768)` + `TSVECTOR` | Atomic index swaps via `is_current`; `HNSW` cosine + `GIN` FTS indexes |
| `bid_packets` | Generated tender checklists (`required_documents` JSONB with page citations), readiness score, and resume-style sections | Unique `(organization_id, tender_id)`; exports to PDF (`PyMuPDF`) & DOCX (`python-docx`) |

---

## Project Folder Structure

```text
tender-intelligence/
├── Makefile                                  # Native macOS dev, migrate, worker, lint, test shortcuts
├── README.md                                 # Architecture, schema, folder guide, and setup
├── docs/
│   └── RUNBOOK.md                            # Local run commands, migrations, curl API walkthrough
├── notebooks/
│   ├── 01_document_and_data_store_pipeline.ipynb  # PyMuPDF parse, SHA-256 versioning, E5 chunk indexing
│   ├── 02_rag_and_retrieval_pipeline.ipynb        # Hybrid pgvector+FTS RRF, rerank, citations, eval harness
│   ├── requirements-notebooks.txt                 # Notebook ML/RAG dependencies
│   └── sample_data/
│       └── sample_tender_rfp.pdf                  # Sample multi-clause tender RFP for notebook tests
└── backend/
    ├── pyproject.toml                        # Dependencies, ruff (100-char), strict mypy, pytest config
    ├── alembic.ini                           # Alembic configuration
    ├── alembic/
    │   ├── env.py                            # Reads DATABASE_URL from app Settings
    │   └── versions/
    │       ├── 0001_linked_core_documents_and_pgvector.py  # Core tables, documents, pgvector HNSW, FTS
    │       ├── 0002_rls_policies.py                        # Multi-tenant PostgreSQL Row Level Security
    │       ├── 0003_website_links_index.py                 # 4-hr sync URLs & is_current swap columns
    │       ├── 0004_msme_categories.py                     # MSME org preferences & tender EMD/value filters
    │       ├── 0005_category_master.py                     # Seeded DB category_master table + RLS
    │       └── 0006_bid_vault_and_documents.py             # Organization Vault & bid_packets table
    ├── app/
    │   ├── main.py                           # FastAPI app factory, CORS, SafeHttpClient lifecycle
    │   ├── api/v1/
    │   │   ├── router.py                     # Aggregates all /api/v1 routers
    │   │   ├── deps.py                       # Per-request RLS session wiring & DI providers
    │   │   ├── health.py                     # GET /api/v1/health
    │   │   ├── auth.py                       # Register, login, /me
    │   │   ├── categories.py                 # DB-backed GET/POST /api/v1/categories
    │   │   ├── organizations.py              # Company Vault & MSME profile (/me, /categories)
    │   │   ├── tenders.py                    # CRUD, MSME/value filters, /summary, /suggestions, /activity
    │   │   ├── documents.py                  # Large PDF /upload, /upload-url, and document listing
    │   │   ├── bids.py                       # Bid checklist generation & PDF/DOCX exports
    │   │   ├── ingestion.py                  # Portal registration & deterministic crawl trigger
    │   │   └── websites.py                   # 4-hr URL registration & sync endpoints
    │   ├── core/
    │   │   ├── auth.py                       # scrypt password hashing & HS256 JWT verification
    │   │   ├── config.py                     # Pydantic Settings (.env, limits, storage bucket)
    │   │   ├── logging.py                    # Structured logging + trace context
    │   │   └── security.py                   # SSRF protection (domain allowlist, private IP blocking)
    │   ├── db/
    │   │   ├── base.py                       # SQLAlchemy engine/pool, Session factory, RLS context setter
    │   │   └── models.py                     # SQLAlchemy 2.0 ORM models for all 12 tables
    │   ├── domain/
    │   │   ├── models.py                     # Framework-independent domain dataclasses
    │   │   ├── rules.py                      # URL canonicalization, keyset cursors, state rules
    │   │   ├── categorizer.py                # DB-driven keyword classification & MSME/EMD extraction
    │   │   ├── bid_builder.py                # Chunk checklist extractor & MSME/Enterprise packet maker
    │   │   └── document_export.py            # Binary PDF (PyMuPDF Story) & Word DOCX renderers
    │   ├── connectors/
    │   │   ├── base.py                       # SSRF-safe HTTP client & TenderConnector ABC
    │   │   ├── portal_bs4.py                 # Configurable BeautifulSoup4 portal scraper
    │   │   └── registry.py                   # Connector dispatch by portal slug
    │   ├── ingestion/
    │   │   └── service.py                    # Bounded crawl orchestration with idempotency
    │   ├── repositories/
    │   │   ├── auth_repo.py                  # User registration & org bootstrapping
    │   │   ├── bid_repo.py                   # Generated bid_packets persistence
    │   │   ├── category_repo.py              # DB category_master & keyword loader
    │   │   ├── document_repo.py              # Document, version, & batched chunk writes
    │   │   ├── ingestion_repo.py             # Crawl jobs & activity logs
    │   │   ├── org_repo.py                   # Organization Vault & MSME preferences
    │   │   ├── reporting_repo.py             # Optimized SQL summary CTEs & personalized suggestions
    │   │   ├── tender_repo.py                # Tender upsert, joins, & keyset pagination
    │   │   ├── vector_repo.py                # pgvector cosine & FTS RRF hybrid search
    │   │   └── website_repo.py               # 4-hr website_links polling & atomic index swap
    │   ├── schemas/                          # Pydantic v2 request/response contracts
    │   │   ├── auth.py, bid.py, category.py, document.py
    │   │   └── ingestion.py, organization.py, tender.py, website.py
    │   ├── storage/
    │   │   └── object_store.py               # SupabaseObjectStorage + LocalDiskObjectStorage
    │   └── workers/
    │       ├── pdf_indexer.py                # Stream-to-disk SHA-256 & batched page PDF indexer
    │       ├── scheduler.py                  # 4-hr polling worker CLI (--once or daemon)
    │       └── sync_service.py               # URL change detection & atomic document swap
    └── tests/
        ├── conftest.py                       # In-memory doubles & FastAPI TestClient fixture
        ├── fixtures/                         # Sample HTML portal fixtures
        ├── unit/                             # Categorizer, cursor, connector, SSRF, URL tests
        └── integration/                      # API flows, PDF/DOCX Bid Builder, live Supabase RLS+pgvector
```

---

## Quickstart (Native macOS — No Docker)

Configure `backend/.env` using `backend/.env.example` (Supabase Pooler `DATABASE_URL` with `?sslmode=require`, `SUPABASE_JWT_SECRET`, and optionally `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY` for Supabase Storage), then run:

```bash
make install          # Creates backend/.venv (Python 3.11) and installs packages
make migrate          # Runs Alembic 0001 -> 0006 against PostgreSQL
make dev              # Starts FastAPI on http://127.0.0.1:8000
make worker           # Optional: starts 4-hour background website_links poller
make check            # Runs ruff lint, strict mypy, and pytest
```

For full live PostgreSQL + `pgvector` + RLS integration tests:
```bash
cd backend
TEST_DATABASE_URL="<YOUR_SUPABASE_POOLER_URL>" .venv/bin/pytest -v
```

See [docs/RUNBOOK.md](docs/RUNBOOK.md) for API walkthroughs and notebook execution commands.
