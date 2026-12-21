from datetime import UTC, datetime, timedelta
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.domain.models import WebsiteLinkRecord
from app.shared.database.models import Document, DocumentChunk, DocumentVersion, WebsiteLink


class WebsiteRepositoryProtocol(Protocol):
    def upsert_website_link(
        self,
        *,
        organization_id: UUID,
        portal_id: UUID | None,
        tender_id: UUID | None,
        created_by_user_id: UUID | None,
        name: str,
        website_url: str,
        allowed_domains: list[str],
        scraper_config: dict[str, Any],
        sync_interval_hours: int,
    ) -> WebsiteLinkRecord: ...

    def get_website_link(
        self, organization_id: UUID, website_id: UUID
    ) -> WebsiteLinkRecord | None: ...

    def list_website_links(self, organization_id: UUID) -> list[WebsiteLinkRecord]: ...

    def list_due_website_links(
        self, *, organization_id: UUID | None = None, limit: int = 50
    ) -> list[WebsiteLinkRecord]: ...

    def attach_tender_id(
        self, organization_id: UUID, website_id: UUID, tender_id: UUID
    ) -> None: ...

    def mark_sync_result(
        self,
        *,
        organization_id: UUID,
        website_id: UUID,
        sync_interval_hours: int,
        last_status: str,
        last_content_hash: str | None = None,
        last_error: str | None = None,
    ) -> WebsiteLinkRecord: ...

    def swap_current_document_index(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        filename: str,
        mime_type: str,
        sha256: str,
        source_url: str,
        parser_name: str,
        page_count: int,
        chunks: list[dict[str, Any]],
        embeddings: list[list[float]],
    ) -> tuple[UUID, int]: ...


def _orm_to_website(row: WebsiteLink) -> WebsiteLinkRecord:
    return WebsiteLinkRecord(
        id=row.id,
        organization_id=row.organization_id,
        portal_id=row.portal_id,
        tender_id=row.tender_id,
        created_by_user_id=row.created_by_user_id,
        name=row.name,
        website_url=row.website_url,
        allowed_domains=list(row.allowed_domains or []),
        scraper_config=dict(row.scraper_config or {}),
        sync_interval_hours=row.sync_interval_hours,
        is_active=row.is_active,
        last_fetched_at=row.last_fetched_at,
        next_fetch_at=row.next_fetch_at,
        last_content_hash=row.last_content_hash,
        last_status=row.last_status,
        last_error=row.last_error,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class SqlAlchemyWebsiteRepository:
    """SQLAlchemy 2.0 repository for DB-stored website_links and atomic index swaps."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def upsert_website_link(
        self,
        *,
        organization_id: UUID,
        portal_id: UUID | None,
        tender_id: UUID | None,
        created_by_user_id: UUID | None,
        name: str,
        website_url: str,
        allowed_domains: list[str],
        scraper_config: dict[str, Any],
        sync_interval_hours: int,
    ) -> WebsiteLinkRecord:
        existing = self._session.scalars(
            select(WebsiteLink).where(
                WebsiteLink.organization_id == organization_id,
                WebsiteLink.website_url == website_url,
            )
        ).first()
        now = datetime.now(UTC)
        if existing:
            existing.name = name
            existing.portal_id = portal_id or existing.portal_id
            existing.tender_id = tender_id or existing.tender_id
            existing.allowed_domains = list(allowed_domains)
            existing.scraper_config = dict(scraper_config)
            existing.sync_interval_hours = sync_interval_hours
            existing.is_active = True
            existing.updated_at = now
            self._session.flush()
            self._session.refresh(existing)
            return _orm_to_website(existing)

        row = WebsiteLink(
            organization_id=organization_id,
            portal_id=portal_id,
            tender_id=tender_id,
            created_by_user_id=created_by_user_id,
            name=name,
            website_url=website_url,
            allowed_domains=list(allowed_domains),
            scraper_config=dict(scraper_config),
            sync_interval_hours=sync_interval_hours,
            next_fetch_at=now,
        )
        self._session.add(row)
        self._session.flush()
        self._session.refresh(row)
        return _orm_to_website(row)

    def get_website_link(self, organization_id: UUID, website_id: UUID) -> WebsiteLinkRecord | None:
        row = self._session.scalars(
            select(WebsiteLink).where(
                WebsiteLink.organization_id == organization_id,
                WebsiteLink.id == website_id,
            )
        ).first()
        return _orm_to_website(row) if row else None

    def list_website_links(self, organization_id: UUID) -> list[WebsiteLinkRecord]:
        rows = self._session.scalars(
            select(WebsiteLink)
            .where(WebsiteLink.organization_id == organization_id)
            .order_by(WebsiteLink.created_at.desc())
        ).all()
        return [_orm_to_website(r) for r in rows]

    def list_due_website_links(
        self, *, organization_id: UUID | None = None, limit: int = 50
    ) -> list[WebsiteLinkRecord]:
        now = datetime.now(UTC)
        stmt = select(WebsiteLink).where(
            WebsiteLink.is_active.is_(True),
            WebsiteLink.next_fetch_at <= now,
        )
        if organization_id is not None:
            stmt = stmt.where(WebsiteLink.organization_id == organization_id)
        stmt = stmt.order_by(WebsiteLink.next_fetch_at.asc()).limit(limit)
        return [_orm_to_website(r) for r in self._session.scalars(stmt).all()]

    def attach_tender_id(self, organization_id: UUID, website_id: UUID, tender_id: UUID) -> None:
        self._session.execute(
            update(WebsiteLink)
            .where(WebsiteLink.organization_id == organization_id, WebsiteLink.id == website_id)
            .values(tender_id=tender_id)
        )

    def mark_sync_result(
        self,
        *,
        organization_id: UUID,
        website_id: UUID,
        sync_interval_hours: int,
        last_status: str,
        last_content_hash: str | None = None,
        last_error: str | None = None,
    ) -> WebsiteLinkRecord:
        row = self._session.scalars(
            select(WebsiteLink)
            .where(WebsiteLink.organization_id == organization_id, WebsiteLink.id == website_id)
            .with_for_update()
        ).first()
        if not row:
            raise LookupError(f"WebsiteLink {website_id} not found.")

        now = datetime.now(UTC)
        row.last_fetched_at = now
        row.next_fetch_at = now + timedelta(hours=sync_interval_hours)
        row.last_status = last_status
        row.last_error = last_error
        if last_content_hash is not None:
            row.last_content_hash = last_content_hash
        row.updated_at = now
        self._session.flush()
        self._session.refresh(row)
        return _orm_to_website(row)

    def swap_current_document_index(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        filename: str,
        mime_type: str,
        sha256: str,
        source_url: str,
        parser_name: str,
        page_count: int,
        chunks: list[dict[str, Any]],
        embeddings: list[list[float]],
    ) -> tuple[UUID, int]:
        """Insert a new DocumentVersion + chunks and atomically switch is_current to new info."""
        doc = self._session.scalars(
            select(Document)
            .where(
                Document.organization_id == organization_id,
                Document.tender_id == tender_id,
                Document.storage_path == f"url:{source_url}",
            )
            .with_for_update()
        ).first()
        if doc is None:
            doc = Document(
                organization_id=organization_id,
                tender_id=tender_id,
                filename=filename,
                mime_type=mime_type,
                sha256=sha256,
                storage_path=f"url:{source_url}",
            )
            self._session.add(doc)
            self._session.flush()
        else:
            doc.sha256 = sha256

        max_ver = self._session.scalar(
            select(func.coalesce(func.max(DocumentVersion.version_number), 0)).where(
                DocumentVersion.document_id == doc.id
            )
        )
        next_ver_num = int(max_ver or 0) + 1

        # Flip this document's old versions and chunks before activating the new version
        self._session.execute(
            update(DocumentVersion)
            .where(DocumentVersion.document_id == doc.id, DocumentVersion.is_current.is_(True))
            .values(is_current=False)
        )
        self._session.execute(
            update(DocumentChunk)
            .where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.document_version_id.in_(
                    select(DocumentVersion.id).where(DocumentVersion.document_id == doc.id)
                ),
                DocumentChunk.is_current.is_(True),
            )
            .values(is_current=False)
        )

        new_ver = DocumentVersion(
            organization_id=organization_id,
            document_id=doc.id,
            version_number=next_ver_num,
            source_url=source_url,
            parser_name=parser_name,
            parser_version="1.0",
            page_count=page_count,
            status="parsed",
            is_current=True,
        )
        self._session.add(new_ver)
        self._session.flush()
        doc.current_version_id = new_ver.id

        for chunk, vec in zip(chunks, embeddings, strict=True):
            self._session.add(
                DocumentChunk(
                    organization_id=organization_id,
                    tender_id=tender_id,
                    document_version_id=new_ver.id,
                    page_number=int(chunk.get("page_number", 1)),
                    section_path=chunk.get("section_path"),
                    content=str(chunk["content"]),
                    chunk_metadata=dict(chunk.get("metadata") or {}),
                    embedding=vec,
                    is_current=True,
                )
            )
        self._session.flush()
        return new_ver.id, len(chunks)
