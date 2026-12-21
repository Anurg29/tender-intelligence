import os
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from app.modules.ask_ai.vector_repository import SqlAlchemyVectorRepository
from app.modules.documents.repair_index import (
    count_zero_vectors,
    find_hidden_documents,
    fix_zero_vectors,
    restore_hidden_documents,
)
from app.modules.documents.repository import SqlAlchemyDocumentRepository
from app.modules.tenders.repository import SqlAlchemyTenderRepository
from app.shared.database.base import (
    create_db_engine,
    create_session_factory,
    set_organization_context,
)
from app.shared.database.models import DocumentChunk, Organization

TEST_DB_URL = os.getenv("TEST_DATABASE_URL", "")


@pytest.mark.skipif(not TEST_DB_URL, reason="Set TEST_DATABASE_URL to run live PostgreSQL tests.")
def test_multi_document_search_and_repair_on_postgres() -> None:
    engine = create_db_engine(TEST_DB_URL)
    factory = create_session_factory(engine)
    org_id = uuid4()
    try:
        with factory() as session, session.begin():
            session.add(Organization(id=org_id, name="Repair Test"))
            session.flush()
            set_organization_context(session, org_id)
            tender, _ = SqlAlchemyTenderRepository(session).upsert_tender(
                organization_id=org_id,
                portal_id=None,
                created_by_user_id=None,
                portal_slug="p",
                title="T",
                issuing_authority=None,
                reference_number="R",
                tender_url=f"https://portal.example.org/{org_id}",
                published_at=None,
                deadline_at=None,
                status="open",
                extra_data={},
            )
            repo = SqlAlchemyDocumentRepository(session)

            def add(name: str, value: float) -> UUID:
                doc, ver = repo.create_parsing_version(
                    organization_id=org_id,
                    tender_id=tender.id,
                    uploaded_by_user_id=None,
                    filename=name,
                    mime_type="application/pdf",
                    sha256=uuid4().hex * 2,
                    storage_path=name,
                    parser_name="t",
                    page_count=1,
                )
                repo.append_chunk_batch(
                    organization_id=org_id,
                    tender_id=tender.id,
                    document_version_id=ver,
                    chunks=[{"page_number": 1, "content": f"{name} turnover"}],
                    embeddings=[[value] * 768],
                )
                repo.activate_version(
                    organization_id=org_id,
                    tender_id=tender.id,
                    document_id=doc.id,
                    version_id=ver,
                    page_count=1,
                )
                return doc.id

            def found() -> set[str]:
                hits = SqlAlchemyVectorRepository(session).hybrid_search_rrf(
                    organization_id=org_id,
                    query_text="turnover",
                    query_embedding=[0.1] * 768,
                    tender_id=tender.id,
                )
                return {h.content.split()[0] for h in hits}

            rfp = add("rfp", 0.1)
            add("annex", 0.2)
            old = add("old", 0.3)
            assert found() == {"rfp", "annex", "old"}

            repo.retire_document(organization_id=org_id, tender_id=tender.id, document_id=old)
            assert found() == {"rfp", "annex"}

            # Recreate the damage left by the old code: a hidden document and zero vectors.
            session.query(DocumentChunk).filter(DocumentChunk.content == "rfp turnover").update(
                {"is_current": False, "embedding": [0.0] * 768}
            )
            assert count_zero_vectors(session, org_id) == 1
            # The deliberately retired document must not be offered for restoring.
            assert [h.document_id for h in find_hidden_documents(session, org_id)] == [rfp]
            assert restore_hidden_documents(session, org_id) == 1
            assert found() == {"rfp", "annex"}

        assert fix_zero_vectors(factory, org_id, lambda t: [[0.1] * 768 for _ in t]) == 1
        with factory() as session, session.begin():
            set_organization_context(session, org_id)
            assert count_zero_vectors(session, org_id) == 0
            norm = session.scalar(
                select(func.min(func.vector_norm(DocumentChunk.embedding))).where(
                    DocumentChunk.organization_id == org_id
                )
            )
            assert norm is not None and norm > 0
    finally:
        with factory() as session, session.begin():
            set_organization_context(session, org_id)
            session.query(Organization).filter(Organization.id == org_id).delete()
        engine.dispose()
