# Operator Runbook — Linked Backend, Auth & RAG Notebooks (No Docker)

## 1. Prerequisites
- Python 3.11+ & `uv`
- Managed **Supabase** project (`DATABASE_URL` via IPv4 Shared Session Pooler, `SUPABASE_URL`, `SUPABASE_JWT_SECRET`)
- Optional `GEMINI_API_KEY` in `backend/.env` for live Gemini RAG generation in Notebook 02 (falls back to deterministic extractive evidence if unset)
- Optional (for Week 2+ queues): `brew install redis && brew services start redis`

## 2. Environment Setup
```bash
make install
cp backend/.env.example backend/.env
```
Configure `DATABASE_URL` (Supabase Shared Session Pooler URI with `?sslmode=require`), `SUPABASE_URL`, `SUPABASE_JWT_SECRET`, and optional `GEMINI_API_KEY` in `backend/.env` (never commit `.env`).

## 3. Apply Alembic Migrations
```bash
make migrate
```
Applies:
1. `0001_linked_core` (`organizations`, `users`, `portals`, `tenders`, `crawl_jobs`, `documents`, `document_versions`, `document_chunks` with HNSW + GIN indexes, `activity_logs`)
2. `0002_rls_policies` (`public.app_current_organization_id()` and Row Level Security across all organization tables)

## 4. Run the API Server & Auth Flow
```bash
make dev
```
OpenAPI docs: `http://localhost:8000/docs`

```bash
# Register a user (auto-creates an isolated organization + issues JWT)
curl -s -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"alice@example.com","password":"StrongPassword123","full_name":"Alice Doe","organization_name":"Acme Tenders"}'

# Login & inspect profile
curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"alice@example.com","password":"StrongPassword123"}'

# Record user tender activity & fetch personalized suggestions
curl -s -X POST http://localhost:8000/api/v1/tenders/<TENDER_ID>/activity \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"action":"saved"}'

curl -s http://localhost:8000/api/v1/tenders/suggestions \
  -H "Authorization: Bearer <TOKEN>"

# Store a website URL in DB and run the 4-hour re-indexing worker
curl -s -X POST http://localhost:8000/api/v1/websites \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"name":"Target RFP","website_url":"https://YOUR-PORTAL/rfp.pdf","sync_interval_hours":4}'

# Run one immediate DB sync cycle or start the 4-hour native worker
make sync-once
make worker
```

## 5. Run the `.ipynb` Document Store & RAG Pipelines
Install notebook dependencies once into `backend/.venv`:
```bash
uv pip install --python backend/.venv/bin/python -r notebooks/requirements-notebooks.txt
```
Execute both notebooks against live Supabase:
```bash
HF_HUB_DISABLE_XET=1 PATH="$PWD/backend/.venv/bin:$PATH" backend/.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/01_document_and_data_store_pipeline.ipynb
HF_HUB_DISABLE_XET=1 PATH="$PWD/backend/.venv/bin:$PATH" backend/.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/02_rag_and_retrieval_pipeline.ipynb
```

## 6. Run Quality & Verification Checks
```bash
make check
```
To run the live Supabase PostgreSQL RLS + `pgvector` + auth integration test:
```bash
cd backend
TEST_DATABASE_URL="<SQLALCHEMY_POSTGRES_URL>" .venv/bin/pytest -v tests/integration/test_rls_and_pgvector_postgres.py
```
