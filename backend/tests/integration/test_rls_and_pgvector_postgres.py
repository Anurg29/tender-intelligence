import os
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.core.auth import hash_password
from app.modules.analytics.repository import SqlAlchemyReportingRepository
from app.modules.ask_ai.vector_repository import SqlAlchemyVectorRepository
from app.modules.auth.repository import SqlAlchemyAuthRepository
from app.modules.bid_management.repository import SqlAlchemyBidRepository
from app.modules.categories.repository import SqlAlchemyCategoryRepository
from app.modules.documents.repository import SqlAlchemyDocumentRepository
from app.modules.organizations.repository import SqlAlchemyOrgRepository
from app.modules.tenders.repository import SqlAlchemyTenderRepository
from app.modules.websites.ingestion_repository import SqlAlchemyIngestionRepository
from app.modules.websites.repository import SqlAlchemyWebsiteRepository
from app.shared.database.base import (
    create_db_engine,
    create_session_factory,
    set_organization_context,
)
from app.shared.database.models import DocumentChunk, Organization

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
                SqlAlchemyOrgRepository(session).update_profile(
                    org_a_id,
                    business_categories=["electrical-solar"],
                    preferred_states=["Maharashtra"],
                    is_msme_registered=True,
                    max_emd_inr=100_000,
                )
                tender_repo = SqlAlchemyTenderRepository(session)
                ing_repo = SqlAlchemyIngestionRepository(session)
                t1, _ = tender_repo.upsert_tender(
                    organization_id=org_a_id,
                    portal_id=None,
                    created_by_user_id=user_a.id,
                    portal_slug="rls_portal",
                    category="electrical-solar",
                    location_state="Maharashtra",
                    emd_amount_inr=25_000,
                    is_msme_exempt=True,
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
                    category="electrical-solar",
                    location_state="Maharashtra",
                    emd_amount_inr=50_000,
                    is_msme_exempt=True,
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

                # Test DB website_links storage + atomic index swap on Supabase
                w_repo = SqlAlchemyWebsiteRepository(session)
                w_link = w_repo.upsert_website_link(
                    organization_id=org_a_id,
                    portal_id=None,
                    tender_id=t1.id,
                    created_by_user_id=user_a.id,
                    name="Live RFP Link",
                    website_url=f"https://portal.example.org/live/{uuid4()}",
                    allowed_domains=["portal.example.org"],
                    scraper_config={},
                    sync_interval_hours=4,
                )
                ver1, _ = w_repo.swap_current_document_index(
                    organization_id=org_a_id,
                    tender_id=t1.id,
                    filename="rfp.html",
                    mime_type="text/html",
                    sha256="hash-v1",
                    source_url=w_link.website_url,
                    parser_name="beautifulsoup",
                    page_count=1,
                    chunks=[{"page_number": 1, "content": "Old EMD is INR 1 lakh."}],
                    embeddings=[[0.02] * 768],
                )
                ver2, _ = w_repo.swap_current_document_index(
                    organization_id=org_a_id,
                    tender_id=t1.id,
                    filename="rfp.html",
                    mime_type="text/html",
                    sha256="hash-v2",
                    source_url=w_link.website_url,
                    parser_name="beautifulsoup",
                    page_count=1,
                    chunks=[{"page_number": 1, "content": "Updated EMD is INR 5 lakh."}],
                    embeddings=[[0.02] * 768],
                )
                assert ver1 != ver2
                current_hits = SqlAlchemyVectorRepository(session).search_similar_chunks(
                    organization_id=org_a_id,
                    query_embedding=[0.02] * 768,
                    tender_id=t1.id,
                    current_only=True,
                )
                # The page's old version is retired; the tender's other content stays searchable.
                assert {h.content for h in current_hits} == {
                    "Updated EMD is INR 5 lakh.",
                    "Minimum annual turnover INR 50 lakh over three financial years.",
                }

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

                # Verify category_master is populated and readable across RLS sessions
                cat_repo = SqlAlchemyCategoryRepository(session)
                db_cats = cat_repo.list_categories()
                assert any(c.slug == "electrical-solar" for c in db_cats)
                assert "solar" in cat_repo.get_keyword_map().get("electrical-solar", ())

            # Verify Organization Vault, Document storage_path + BidPacket RLS isolation
            with session.begin():
                set_organization_context(session, org_a_id)
                doc_repo = SqlAlchemyDocumentRepository(session)
                doc_rec, ver_id = doc_repo.create_parsing_version(
                    organization_id=org_a_id,
                    tender_id=t1.id,
                    uploaded_by_user_id=user_a.id,
                    filename="large-rfp.pdf",
                    mime_type="application/pdf",
                    sha256="a" * 64,
                    storage_path=f"supabase://tender-documents/{org_a_id}/large-rfp.pdf",
                    parser_name="pymupdf-batched",
                    page_count=10,
                )
                doc_repo.append_chunk_batch(
                    organization_id=org_a_id,
                    tender_id=t1.id,
                    document_version_id=ver_id,
                    chunks=[{"page_number": 1, "content": "Submit GST and Udyam certificate."}],
                    embeddings=[[0.05] * 768],
                )
                doc_repo.activate_version(
                    organization_id=org_a_id,
                    tender_id=t1.id,
                    document_id=doc_rec.id,
                    version_id=ver_id,
                    page_count=10,
                )
                bid_repo = SqlAlchemyBidRepository(session)
                pkt = bid_repo.upsert_bid_packet(
                    organization_id=org_a_id,
                    tender_id=t1.id,
                    created_by_user_id=user_a.id,
                    organization_tier="msme",
                    required_documents=[{"doc_code": "gst_certificate", "status": "ready"}],
                    generated_sections={"cover_letter": "Draft cover letter"},
                    completeness_score=100,
                    status="ready",
                )
                assert pkt.tender_id == t1.id

            with session.begin():
                session.execute(text("SET LOCAL ROLE authenticated"))
                set_organization_context(session, org_b_id)
                b_bids = session.execute(
                    text("SELECT id FROM public.bid_packets WHERE tender_id = :tid"),
                    {"tid": t1.id},
                ).fetchall()
                assert b_bids == []
    finally:
        with SessionLocal() as cleanup:
            with cleanup.begin():
                ids = [x for x in (org_a_id, org_b_id) if x is not None]
                if ids:
                    cleanup.query(Organization).filter(Organization.id.in_(ids)).delete(
                        synchronize_session=False
                    )
        engine.dispose()
