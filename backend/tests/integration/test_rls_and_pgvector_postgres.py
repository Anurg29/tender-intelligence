import os
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.core.auth import hash_password
from app.db.base import create_db_engine, create_session_factory, set_organization_context
from app.db.models import DocumentChunk, Organization
from app.repositories.auth_repo import SqlAlchemyAuthRepository
from app.repositories.ingestion_repo import SqlAlchemyIngestionRepository
from app.repositories.reporting_repo import SqlAlchemyReportingRepository
from app.repositories.tender_repo import SqlAlchemyTenderRepository
from app.repositories.vector_repo import SqlAlchemyVectorRepository

TEST_DB_URL = os.getenv("TEST_DATABASE_URL", "")


@pytest.mark.skipif(
    not TEST_DB_URL,
    reason="Set TEST_DATABASE_URL to run live PostgreSQL RLS + pgvector + auth tests.",
)
def test_postgres_rls_auth_suggestions_and_pgvector() -> None:
    engine = create_db_engine(TEST_DB_URL)
    SessionLocal = create_session_factory(engine)
    org_a_id = None
    org_b_id = None

    try:
        with SessionLocal() as session:
            with session.begin():
                auth_repo = SqlAlchemyAuthRepository(session)
                user_a = auth_repo.register_user_with_organization(
                    email=f"alice-{uuid4().hex[:8]}@example.com",
                    full_name="Alice RLS",
                    password_hash=hash_password("SecretPass123"),
                    organization_name="Org A",
                )
                user_b = auth_repo.register_user_with_organization(
                    email=f"bob-{uuid4().hex[:8]}@example.com",
                    full_name="Bob RLS",
                    password_hash=hash_password("SecretPass123"),
                    organization_name="Org B",
                )
                org_a_id = user_a.organization_id
                org_b_id = user_b.organization_id

            with session.begin():
                set_organization_context(session, org_a_id)
                tender_repo = SqlAlchemyTenderRepository(session)
                ing_repo = SqlAlchemyIngestionRepository(session)
                t1, _ = tender_repo.upsert_tender(
                    organization_id=org_a_id,
                    portal_id=None,
                    created_by_user_id=user_a.id,
                    portal_slug="rls_portal",
                    title="Solar Microgrid Tender",
                    issuing_authority="Energy Dept",
                    reference_number="RLS-1",
                    tender_url=f"https://portal.example.org/rls/{uuid4()}",
                    published_at=None,
                    deadline_at=None,
                    status="open",
                    extra_data={},
                )
                t2, _ = tender_repo.upsert_tender(
                    organization_id=org_a_id,
                    portal_id=None,
                    created_by_user_id=user_a.id,
                    portal_slug="rls_portal",
                    title="Solar Battery Storage Tender",
                    issuing_authority="Energy Dept",
                    reference_number="RLS-2",
                    tender_url=f"https://portal.example.org/rls/{uuid4()}",
                    published_at=None,
                    deadline_at=None,
                    status="open",
                    extra_data={},
                )
                ing_repo.log_activity(
                    organization_id=org_a_id,
                    user_id=user_a.id,
                    action="tender.saved",
                    entity_type="tender",
                    entity_id=t1.id,
                    tender_id=t1.id,
                )

                suggestions = SqlAlchemyReportingRepository(session).get_suggested_tenders(
                    organization_id=org_a_id,
                    user_id=user_a.id,
                    limit=5,
                )
                assert [s[0].id for s in suggestions] == [t2.id]
                assert suggestions[0][1] > 0

                session.add(
                    DocumentChunk(
                        organization_id=org_a_id,
                        tender_id=t1.id,
                        page_number=1,
                        section_path="Eligibility",
                        content="Minimum annual turnover INR 50 lakh over three financial years.",
                        chunk_metadata={"page": 1},
                        embedding=[0.01] * 768,
                    )
                )
                session.flush()

                hybrid = SqlAlchemyVectorRepository(session).hybrid_search_rrf(
                    organization_id=org_a_id,
                    query_text="annual turnover",
                    query_embedding=[0.01] * 768,
                    tender_id=t1.id,
                )
                assert len(hybrid) == 1

            # Verify Org B cannot read Org A's users or tenders under RLS role
            with session.begin():
                session.execute(text("SET LOCAL ROLE authenticated"))
                set_organization_context(session, org_b_id)
                b_tenders = session.execute(
                    text("SELECT id FROM public.tenders WHERE id = :tid"),
                    {"tid": t1.id},
                ).fetchall()
                b_users = session.execute(
                    text("SELECT id FROM public.users WHERE id = :uid"),
                    {"uid": user_a.id},
                ).fetchall()
                assert b_tenders == []
                assert b_users == []
    finally:
        with SessionLocal() as cleanup:
            with cleanup.begin():
                ids = [x for x in (org_a_id, org_b_id) if x is not None]
                if ids:
                    cleanup.query(Organization).filter(Organization.id.in_(ids)).delete(
                        synchronize_session=False
                    )
        engine.dispose()
