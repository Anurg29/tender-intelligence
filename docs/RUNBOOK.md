# Operator Runbook — Phase 1 (Non-Docker Native Setup)

## 1. Prerequisites
- Python 3.11+ & `uv`
- Managed **Supabase** project (`DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`)
- Optional (for Week 2+ background queues): `brew install redis && brew services start redis`

## 2. Environment Setup
```bash
make install
cp backend/.env.example backend/.env
```

Edit `backend/.env` with your Supabase credentials (never commit `.env`):
- `DATABASE_URL` (e.g. `postgresql://postgres:<password>@db.<ref>.supabase.co:5432/postgres?sslmode=require`)
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`
- `SUPABASE_JWT_SECRET` (for verifying bearer tokens; in `APP_ENV=development`, `ALLOW_DEV_AUTH_BYPASS=true` allows `X-Dev-Tenant-Id` for local curl testing)

## 3. Apply Alembic Migrations (Schema, pgvector, RLS)
```bash
make migrate
```
This runs `alembic upgrade head` in `backend/`, applying:
1. `0001_week1_core_and_pgvector` (`pgcrypto`, `vector` extensions, `tenants`, `tender_sources`, `tenders`, `ingestion_jobs`, `audit_logs`, `chunks` with HNSW index)
2. `0002_rls_policies` (`public.app_current_tenant_id()` and Row Level Security across all tenant tables)

Seed a default development tenant once (if testing with `DEV_DEFAULT_TENANT_ID`):
```sql
INSERT INTO public.tenants (id, name)
VALUES ('00000000-0000-0000-0000-000000000001', 'Dev Tenant')
ON CONFLICT (id) DO NOTHING;
```

## 4. Run the API Server
```bash
make dev
```
- Health check: `GET http://localhost:8000/api/v1/health`
- OpenAPI docs: `http://localhost:8000/docs`

## 5. Register a Permitted Portal, Trigger a Crawl & Inspect Reporting
```bash
# 1) Register a permitted portal source
curl -s -X POST http://localhost:8000/api/v1/ingestion/sources \
  -H "Content-Type: application/json" \
  -d '{
    "portal_name": "Target Portal",
    "portal_key": "target_portal",
    "base_url": "https://YOUR-PERMITTED-PORTAL/tenders",
    "allowed_domains": ["YOUR-PERMITTED-PORTAL"],
    "connector_config": {
      "listing_mode": "inline_rows",
      "selectors": {
        "row_selector": "tr.tender-row",
        "title_selector": "td.title",
        "link_selector": "td.title a",
        "ref_selector": "td.ref"
      }
    }
  }'

# 2) Trigger a crawl (replace <SOURCE_ID>)
curl -s -X POST http://localhost:8000/api/v1/ingestion/runs \
  -H "Content-Type: application/json" \
  -d '{"source_id": "<SOURCE_ID>"}'

# 3) Inspect crawl status, keyset-paginated tenders, joined detail & summary report
curl -s http://localhost:8000/api/v1/ingestion/runs/<RUN_ID>
curl -s "http://localhost:8000/api/v1/tenders?limit=20"
curl -s http://localhost:8000/api/v1/tenders/<TENDER_ID>
curl -s http://localhost:8000/api/v1/tenders/summary
```

## 6. Run Quality & Verification Checks
```bash
make check
```
To run the live Supabase PostgreSQL RLS + `pgvector` integration test:
```bash
cd backend
TEST_DATABASE_URL="postgresql+psycopg://postgres:<password>@db.<ref>.supabase.co:5432/postgres?sslmode=require" \
  .venv/bin/pytest -v tests/integration/test_rls_and_pgvector_postgres.py
```
