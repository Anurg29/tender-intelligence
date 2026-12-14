import os
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.db.base import create_db_engine, create_session_factory, set_tenant_context
from app.db.models import Chunk, Tenant
from app.repositories.reporting_repo import SqlAlchemyReportingRepository
from app.repositories.tender_repo import SqlAlchemyTenderRepository
from app.repositories.vector_repo import SqlAlchemyVectorRepository

TEST_DB_URL = os.getenv("TEST_DATABASE_URL", "")


@pytest.mark.skipif(
    not TEST_DB_URL,
    reason="Set TEST_DATABASE_URL to run live PostgreSQL RLS + pgvector tests.",
)
def test_postgres_rls_reporting_and_pgvector() -> None:
    engine = create_db_engine(TEST_DB_URL)
    SessionLocal = create_session_factory(engine)
    tenant_a = uuid4()
    tenant_b = uuid4()

    try:
        with SessionLocal() as session:
            with session.begin():
                session.add_all(
                    [Tenant(id=tenant_a, name="Tenant A"), Tenant(id=tenant_b, name="Tenant B")]
                )

            with session.begin():
                set_tenant_context(session, tenant_a)
                repo = SqlAlchemyTenderRepository(session)
                tender_a, created = repo.upsert_tender(
                    tenant_id=tenant_a,
                    source_id=None,
                    portal_id="rls_portal",
                    title="RLS & Vector Tender",
                    authority="Test Authority",
                    tender_reference="RLS-VEC-1",
                    notice_url=f"https://portal.example.org/rls/{tenant_a}",
                    publish_date=None,
                    deadline=None,
                    status="open",
                    raw_metadata={},
                )
                assert created is True
                session.add(
                    Chunk(
                        tenant_id=tenant_a,
                        tender_id=tender_a.id,
                        page_number=1,
                        content="Minimum annual turnover INR 50 lakh.",
                        metadata_json={"page": 1},
                        embedding=[0.01] * 768,
                    )
                )
                session.flush()

                vec_matches = SqlAlchemyVectorRepository(session).search_similar_chunks(
                    tenant_id=tenant_a,
                    query_embedding=[0.01] * 768,
                    tender_id=tender_a.id,
                    top_k=5,
                )
                assert len(vec_matches) == 1
                assert vec_matches[0].similarity > 0.99

                summary = SqlAlchemyReportingRepository(session).get_tender_summary(tenant_a)
                assert summary.total_tenders == 1

            # Verify Tenant B cannot read Tenant A under RLS role
            with session.begin():
                session.execute(text("SET LOCAL ROLE authenticated"))
                set_tenant_context(session, tenant_b)
                b_tenders = session.execute(
                    text("SELECT id FROM public.tenders WHERE id = :tid"),
                    {"tid": tender_a.id},
                ).fetchall()
                assert b_tenders == []
    finally:
        with SessionLocal() as cleanup:
            with cleanup.begin():
                cleanup.execute(
                    text("DELETE FROM public.tenants WHERE id IN (:a, :b)"),
                    {"a": tenant_a, "b": tenant_b},
                )
        engine.dispose()
