from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.domain.models import DocumentRecord
from app.shared.database.models import Document, DocumentChunk, DocumentVersion


class DocumentRepositoryProtocol(Protocol):
    def get_document(self, organization_id: UUID, document_id: UUID) -> DocumentRecord | None: ...

    def get_document_by_sha(
        self, organization_id: UUID, tender_id: UUID, sha256: str
    ) -> DocumentRecord | None: ...

    def create_parsing_version(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        uploaded_by_user_id: UUID | None,
        filename: str,
        mime_type: str,
        sha256: str,
        storage_path: str,
        parser_name: str,
        page_count: int,
        document_category: str = "notice",
        scan_confidence_score: float | None = None,
        requires_scan_review: bool = False,
        extracted_tender_summary: dict[str, Any] | None = None,
    ) -> tuple[DocumentRecord, UUID]: ...

    def append_chunk_batch(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        document_version_id: UUID,
        chunks: list[dict[str, Any]],
        embeddings: list[list[float]],
    ) -> int: ...

    def activate_version(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        document_id: UUID,
        version_id: UUID,
        page_count: int,
    ) -> DocumentRecord: ...

    def retire_document(
        self, *, organization_id: UUID, tender_id: UUID, document_id: UUID
    ) -> None: ...

    def list_documents(
        self, organization_id: UUID, *, tender_id: UUID | None = None
    ) -> list[DocumentRecord]: ...

    def list_tender_chunks(
        self, organization_id: UUID, tender_id: UUID, *, limit: int = 250
    ) -> list[dict[str, Any]]: ...

    def get_document_page_excerpt(
        self,
        organization_id: UUID,
        document_id: UUID,
        *,
        page_number: int = 1,
    ) -> dict[str, Any] | None: ...


def _orm_to_doc(
    doc: Document,
    *,
    chunk_count: int = 0,
    version_number: int = 1,
    document_category: str = "notice",
    scan_confidence_score: float | None = None,
    requires_scan_review: bool = False,
) -> DocumentRecord:
    return DocumentRecord(
        id=doc.id,
        organization_id=doc.organization_id,
        tender_id=doc.tender_id,
        uploaded_by_user_id=doc.uploaded_by_user_id,
        filename=doc.filename,
        mime_type=doc.mime_type,
        sha256=doc.sha256,
        storage_path=doc.storage_path,
        current_version_id=doc.current_version_id,
        created_at=doc.created_at,
        chunk_count=chunk_count,
        version_number=version_number,
        document_category=document_category,
        scan_confidence_score=scan_confidence_score,
        requires_scan_review=requires_scan_review,
    )


class SqlAlchemyDocumentRepository:
    """SQLAlchemy repository for tender documents, versions, and batched chunk indexing."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_document(self, organization_id: UUID, document_id: UUID) -> DocumentRecord | None:
        row = self._session.scalars(
            select(Document).where(
                Document.organization_id == organization_id,
                Document.id == document_id,
            )
        ).first()
        if not row:
            return None
        cnt = self._session.scalar(
            select(func.count(DocumentChunk.id)).where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.document_version_id == row.current_version_id,
                DocumentChunk.is_current.is_(True),
            )
        )
        return _orm_to_doc(row, chunk_count=int(cnt or 0))

    def get_document_by_sha(
        self, organization_id: UUID, tender_id: UUID, sha256: str
    ) -> DocumentRecord | None:
        row = self._session.scalars(
            select(Document).where(
                Document.organization_id == organization_id,
                Document.tender_id == tender_id,
                Document.sha256 == sha256,
            )
        ).first()
        if not row:
            return None
        cnt = self._session.scalar(
            select(func.count(DocumentChunk.id)).where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.tender_id == tender_id,
                DocumentChunk.document_version_id == row.current_version_id,
                DocumentChunk.is_current.is_(True),
            )
        )
        return _orm_to_doc(row, chunk_count=int(cnt or 0))

    def create_parsing_version(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        uploaded_by_user_id: UUID | None,
        filename: str,
        mime_type: str,
        sha256: str,
        storage_path: str,
        parser_name: str,
        page_count: int,
        document_category: str = "notice",
        scan_confidence_score: float | None = None,
        requires_scan_review: bool = False,
        extracted_tender_summary: dict[str, Any] | None = None,
    ) -> tuple[DocumentRecord, UUID]:
        doc = self._session.scalars(
            select(Document)
            .where(
                Document.organization_id == organization_id,
                Document.tender_id == tender_id,
                Document.sha256 == sha256,
            )
            .with_for_update()
        ).first()
        if doc is None:
            doc = Document(
                organization_id=organization_id,
                tender_id=tender_id,
                uploaded_by_user_id=uploaded_by_user_id,
                filename=filename,
                mime_type=mime_type,
                sha256=sha256,
                storage_path=storage_path,
            )
            self._session.add(doc)
            self._session.flush()
        else:
            doc.storage_path = storage_path
            doc.filename = filename

        max_ver = self._session.scalar(
            select(func.coalesce(func.max(DocumentVersion.version_number), 0)).where(
                DocumentVersion.document_id == doc.id
            )
        )
        next_ver_num = int(max_ver or 0) + 1
        ver = DocumentVersion(
            organization_id=organization_id,
            document_id=doc.id,
            version_number=next_ver_num,
            source_url=storage_path,
            parser_name=parser_name,
            parser_version="1.0",
            page_count=page_count,
            status="parsed",
            document_category=document_category,
            scan_confidence_score=scan_confidence_score,
            requires_scan_review=requires_scan_review,
            extracted_tender_summary=dict(extracted_tender_summary or {}),
            is_current=False,
        )
        self._session.add(ver)
        self._session.flush()
        return (
            _orm_to_doc(
                doc,
                version_number=next_ver_num,
                document_category=document_category,
                scan_confidence_score=scan_confidence_score,
                requires_scan_review=requires_scan_review,
            ),
            ver.id,
        )

    def append_chunk_batch(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        document_version_id: UUID,
        chunks: list[dict[str, Any]],
        embeddings: list[list[float]],
    ) -> int:
        for chunk, vec in zip(chunks, embeddings, strict=True):
            self._session.add(
                DocumentChunk(
                    organization_id=organization_id,
                    tender_id=tender_id,
                    document_version_id=document_version_id,
                    page_number=int(chunk.get("page_number", 1)),
                    section_path=chunk.get("section_path"),
                    content=str(chunk["content"]),
                    chunk_metadata=dict(chunk.get("metadata") or {}),
                    embedding=vec,
                    is_current=False,
                )
            )
        self._session.flush()
        return len(chunks)

    def activate_version(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        document_id: UUID,
        version_id: UUID,
        page_count: int,
    ) -> DocumentRecord:
        self._session.execute(
            update(DocumentVersion)
            .where(DocumentVersion.document_id == document_id, DocumentVersion.is_current.is_(True))
            .values(is_current=False)
        )
        self._session.execute(
            update(DocumentChunk)
            .where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.tender_id == tender_id,
                DocumentChunk.document_version_id.in_(
                    select(DocumentVersion.id).where(
                        DocumentVersion.document_id == document_id,
                        DocumentVersion.id != version_id,
                    )
                ),
                DocumentChunk.is_current.is_(True),
            )
            .values(is_current=False)
        )
        self._session.execute(
            update(DocumentVersion)
            .where(DocumentVersion.id == version_id)
            .values(status="parsed", page_count=page_count, is_current=True)
        )
        self._session.execute(
            update(DocumentChunk)
            .where(DocumentChunk.document_version_id == version_id)
            .values(is_current=True)
        )
        self._session.execute(
            update(Document).where(Document.id == document_id).values(current_version_id=version_id)
        )
        self._session.flush()
        doc = self._session.scalars(select(Document).where(Document.id == document_id)).one()
        cnt = self._session.scalar(
            select(func.count(DocumentChunk.id)).where(
                DocumentChunk.document_version_id == version_id,
                DocumentChunk.is_current.is_(True),
            )
        )
        ver_row = self._session.scalars(
            select(DocumentVersion).where(DocumentVersion.id == version_id)
        ).first()
        return _orm_to_doc(
            doc,
            chunk_count=int(cnt or 0),
            version_number=ver_row.version_number if ver_row else 1,
            document_category=ver_row.document_category if ver_row else "notice",
            scan_confidence_score=ver_row.scan_confidence_score if ver_row else None,
            requires_scan_review=ver_row.requires_scan_review if ver_row else False,
        )

    def retire_document(
        self, *, organization_id: UUID, tender_id: UUID, document_id: UUID
    ) -> None:
        """Remove a superseded document from search while keeping its versions as evidence."""
        doc = self._session.scalars(
            select(Document)
            .where(
                Document.organization_id == organization_id,
                Document.tender_id == tender_id,
                Document.id == document_id,
            )
            .with_for_update()
        ).first()
        if doc is None:
            raise LookupError(f"Document {document_id} not found on this tender.")
        version_ids = select(DocumentVersion.id).where(DocumentVersion.document_id == document_id)
        self._session.execute(
            update(DocumentChunk)
            .where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.document_version_id.in_(version_ids),
                DocumentChunk.is_current.is_(True),
            )
            .values(is_current=False)
        )
        self._session.execute(
            update(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .values(is_current=False)
        )
        doc.current_version_id = None
        self._session.flush()

    def list_documents(
        self, organization_id: UUID, *, tender_id: UUID | None = None
    ) -> list[DocumentRecord]:
        stmt = select(Document).where(Document.organization_id == organization_id)
        if tender_id is not None:
            stmt = stmt.where(Document.tender_id == tender_id)
        stmt = stmt.order_by(Document.created_at.desc())
        docs = self._session.scalars(stmt).all()
        counts_rows = self._session.execute(
            select(DocumentChunk.document_version_id, func.count(DocumentChunk.id))
            .where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.is_current.is_(True),
            )
            .group_by(DocumentChunk.document_version_id)
        ).all()
        counts = {row[0]: int(row[1]) for row in counts_rows if row[0] is not None}
        ver_ids = [d.current_version_id for d in docs if d.current_version_id is not None]
        ver_map: dict[UUID, DocumentVersion] = {}
        if ver_ids:
            ver_rows = self._session.scalars(
                select(DocumentVersion).where(DocumentVersion.id.in_(ver_ids))
            ).all()
            ver_map = {v.id: v for v in ver_rows}
        return [
            _orm_to_doc(
                doc,
                chunk_count=(
                    counts.get(doc.current_version_id, 0)
                    if doc.current_version_id is not None
                    else 0
                ),
                version_number=(
                    ver_map[doc.current_version_id].version_number
                    if doc.current_version_id in ver_map
                    else 1
                ),
                document_category=(
                    ver_map[doc.current_version_id].document_category
                    if doc.current_version_id in ver_map
                    else "notice"
                ),
                scan_confidence_score=(
                    ver_map[doc.current_version_id].scan_confidence_score
                    if doc.current_version_id in ver_map
                    else None
                ),
                requires_scan_review=(
                    ver_map[doc.current_version_id].requires_scan_review
                    if doc.current_version_id in ver_map
                    else False
                ),
            )
            for doc in docs
        ]

    def get_document_page_excerpt(
        self,
        organization_id: UUID,
        document_id: UUID,
        *,
        page_number: int = 1,
    ) -> dict[str, Any] | None:
        doc = self._session.scalars(
            select(Document).where(
                Document.organization_id == organization_id,
                Document.id == document_id,
            )
        ).first()
        if not doc:
            return None
        ver: DocumentVersion | None = None
        if doc.current_version_id is not None:
            ver = self._session.scalars(
                select(DocumentVersion).where(DocumentVersion.id == doc.current_version_id)
            ).first()
        if ver is None:
            ver = self._session.scalars(
                select(DocumentVersion)
                .where(DocumentVersion.document_id == doc.id)
                .order_by(DocumentVersion.version_number.desc())
            ).first()

        stmt = (
            select(DocumentChunk)
            .where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.page_number == page_number,
            )
            .order_by(DocumentChunk.created_at.asc())
        )
        if ver is not None:
            stmt = stmt.where(DocumentChunk.document_version_id == ver.id)
        else:
            stmt = stmt.where(DocumentChunk.tender_id == doc.tender_id)
        chunk_rows = list(self._session.scalars(stmt).all())
        sections = [
            str(ch.section_path)
            for ch in chunk_rows
            if ch.section_path
        ]
        unique_sections = list(dict.fromkeys(sections))
        page_text = "\n\n".join(ch.content for ch in chunk_rows if ch.content)
        return {
            "document_id": doc.id,
            "filename": doc.filename,
            "version_number": ver.version_number if ver else 1,
            "document_category": ver.document_category if ver else "notice",
            "page_number": page_number,
            "requires_scan_review": ver.requires_scan_review if ver else False,
            "scan_confidence_score": ver.scan_confidence_score if ver else None,
            "sections": unique_sections,
            "page_text": page_text,
        }

    def list_tender_chunks(
        self, organization_id: UUID, tender_id: UUID, *, limit: int = 250
    ) -> list[dict[str, Any]]:
        rows = self._session.scalars(
            select(DocumentChunk)
            .where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.tender_id == tender_id,
                DocumentChunk.is_current.is_(True),
            )
            .order_by(DocumentChunk.page_number.asc(), DocumentChunk.created_at.asc())
            .limit(limit)
        ).all()
        return [
            {
                "id": str(row.id),
                "page_number": row.page_number,
                "section_path": row.section_path,
                "content": row.content,
            }
            for row in rows
        ]
