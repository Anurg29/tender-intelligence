# Tender Intelligence Platform — Phase 1 (Week 1 Foundation)

Modular monolith backend built with **FastAPI**, **SQLAlchemy 2.0**, **Alembic**, **BeautifulSoup4**, and **Managed Supabase (PostgreSQL + pgvector)** — running natively on macOS without Docker.

## Architecture & Data Layer
- **CRUD operations:** SQLAlchemy 2.0 ORM (`DeclarativeBase`, `Session`)
- **Complex joins:** Explicit SQLAlchemy `.outerjoin()` queries (`GET /api/v1/tenders/{id}`)
- **Advanced reporting:** Optimized SQL with CTEs & conditional aggregates (`GET /api/v1/tenders/summary`)
- **Vector similarity search:** PostgreSQL + `pgvector` HNSW cosine similarity helper (`chunks` table + `vector_repo.py`)
- **Large result sets:** Keyset cursor pagination (`(last_crawled_at, id)`) on `GET /api/v1/tenders`
- **Database migrations:** Versioned **Alembic** revisions (`backend/alembic/versions/`)

## Quickstart
See [docs/RUNBOOK.md](docs/RUNBOOK.md) or run targets from [Makefile](Makefile):
```bash
make install
make migrate
make dev
make check
```
