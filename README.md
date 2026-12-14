# Tender Intelligence Platform — Phase 1 & RAG Notebooks

Modular monolith backend built with **FastAPI**, **SQLAlchemy 2.0**, **Alembic**, **BeautifulSoup4**, and **Managed Supabase (PostgreSQL + pgvector)** — running natively on macOS without Docker — plus executable **Jupyter `.ipynb` Document Store, Data Store, and Hybrid RAG pipelines**.

## Architecture & Data Layer
- **Linked Relational Schema:** `organizations`, `users`, `portals`, `tenders`, `crawl_jobs`, `documents`, `document_versions`, `document_chunks`, and `activity_logs` (with direct `user_id`, `tender_id`, and `portal_id` foreign keys and Row Level Security).
- **Auth & Activity Suggestions:** `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me` (`scrypt` + HS256 JWT), `POST /api/v1/tenders/{id}/activity`, and SQL-ranked personalized suggestions at `GET /api/v1/tenders/suggestions`.
- **CRUD & Complex Joins:** SQLAlchemy 2.0 ORM (`DeclarativeBase`, `Session`) + explicit `.outerjoin()` queries.
- **Advanced Reporting & Pagination:** Optimized CTE/aggregate SQL (`GET /api/v1/tenders/summary`) and keyset cursor pagination (`GET /api/v1/tenders`).
- **Vector + Hybrid Search:** PostgreSQL `pgvector` HNSW (`vector_cosine_ops`) + generated `tsvector` GIN index fused via Reciprocal Rank Fusion (`hybrid_search_rrf`).
- **Database Migrations:** Versioned **Alembic** revisions (`backend/alembic/versions/`).

## Notebooks (`notebooks/`)
- [01_document_and_data_store_pipeline.ipynb](notebooks/01_document_and_data_store_pipeline.ipynb): `PyMuPDF` parsing, quality gates, SHA-256 versioning, structure-aware chunking, and `intfloat/multilingual-e5-base` (768-dim) persistence into Supabase.
- [02_rag_and_retrieval_pipeline.ipynb](notebooks/02_rag_and_retrieval_pipeline.ipynb): Hybrid retrieval (`pgvector` + FTS + RRF), cross-encoder reranking, prompt-injection guardrails, Gemini/extractive grounded generation with fail-closed citation validation, user-activity tender suggestions, and Recall@3 / MRR / Citation Validity evaluation.

## Quickstart
See [docs/RUNBOOK.md](docs/RUNBOOK.md) or run targets from [Makefile](Makefile):
```bash
make install
make migrate
make dev
make check
```
