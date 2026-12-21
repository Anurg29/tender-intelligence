"""Report and repair chunks indexed before embeddings and versioning were fixed.

Reports only, unless a repair flag is given:
    python -m app.modules.documents.repair_index
    python -m app.modules.documents.repair_index --fix-vectors
    python -m app.modules.documents.repair_index --restore-hidden
"""

import argparse
import logging
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.infrastructure.ai.embeddings import EmbedFn, embed_checked, resolve_passage_embedder
from app.shared.database.base import (
    create_db_engine,
    create_session_factory,
    set_organization_context,
)
from app.shared.database.models import Document, DocumentChunk, Organization

logger = logging.getLogger(__name__)

_IS_ZERO_VECTOR = func.vector_norm(DocumentChunk.embedding) == 0


@dataclass(frozen=True, slots=True)
class HiddenDocument:
    """A document whose active version has chunks, none of which are searchable."""

    document_id: UUID
    tender_id: UUID
    version_id: UUID
    filename: str


def count_zero_vectors(session: Session, organization_id: UUID) -> int:
    stmt = select(func.count(DocumentChunk.id)).where(
        DocumentChunk.organization_id == organization_id, _IS_ZERO_VECTOR
    )
    return int(session.scalar(stmt) or 0)


def find_hidden_documents(session: Session, organization_id: UUID) -> list[HiddenDocument]:
    chunks = select(DocumentChunk.id).where(
        DocumentChunk.document_version_id == Document.current_version_id
    )
    rows = session.scalars(
        select(Document)
        .where(
            Document.organization_id == organization_id,
            chunks.exists(),
            ~chunks.where(DocumentChunk.is_current.is_(True)).exists(),
        )
        .order_by(Document.tender_id, Document.created_at)
    ).all()
    return [
        HiddenDocument(d.id, d.tender_id, d.current_version_id, d.filename)
        for d in rows
        if d.current_version_id is not None
    ]


def fix_zero_vectors(
    session_factory: sessionmaker[Session],
    organization_id: UUID,
    embed_fn: EmbedFn,
    *,
    batch_size: int = 64,
) -> int:
    """Re-embed zero-vector chunks from their stored text, committing after every batch."""
    fixed = 0
    while True:
        with session_factory() as session, session.begin():
            set_organization_context(session, organization_id)
            chunks = session.scalars(
                select(DocumentChunk)
                .where(DocumentChunk.organization_id == organization_id, _IS_ZERO_VECTOR)
                .limit(batch_size)
            ).all()
            if not chunks:
                return fixed
            vectors = embed_checked(embed_fn, [c.content for c in chunks])
            for chunk, vec in zip(chunks, vectors, strict=True):
                chunk.embedding = vec
        fixed += len(chunks)


def restore_hidden_documents(session: Session, organization_id: UUID) -> int:
    hidden = find_hidden_documents(session, organization_id)
    if hidden:
        session.execute(
            update(DocumentChunk)
            .where(DocumentChunk.document_version_id.in_([h.version_id for h in hidden]))
            .values(is_current=True)
        )
    return len(hidden)


def main() -> None:
    parser = argparse.ArgumentParser(description="Report or repair damaged search-index rows")
    parser.add_argument("--fix-vectors", action="store_true", help="Re-embed zero vectors")
    parser.add_argument(
        "--restore-hidden",
        action="store_true",
        help="Make ALL hidden documents searchable again; review the report first, because "
        "older revisions of a revised PDF are listed too",
    )
    args = parser.parse_args()
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_db_engine(settings.sqlalchemy_database_url)
    session_factory = create_session_factory(engine)
    embed_fn = resolve_passage_embedder(settings)
    try:
        with session_factory() as session:
            org_ids = list(session.scalars(select(Organization.id)).all())
        for org_id in org_ids:
            with session_factory() as session, session.begin():
                set_organization_context(session, org_id)
                zero_count = count_zero_vectors(session, org_id)
                hidden = find_hidden_documents(session, org_id)
                restored = restore_hidden_documents(session, org_id) if args.restore_hidden else 0
            print(f"organization {org_id}: {zero_count} zero vectors, {len(hidden)} hidden docs")
            for doc in hidden:
                print(f"  hidden: tender={doc.tender_id} doc={doc.document_id} {doc.filename}")
            if args.restore_hidden:
                print(f"  restored {restored} documents")
            if args.fix_vectors and zero_count:
                print(f"  re-embedded {fix_zero_vectors(session_factory, org_id, embed_fn)} chunks")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
