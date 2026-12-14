from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import or_, select, tuple_
from sqlalchemy.orm import Session

from app.db.models import Tender, TenderSource
from app.domain.models import TenderRecord, TenderSourceRecord
from app.domain.rules import decode_tender_cursor, encode_tender_cursor


class TenderRepositoryProtocol(Protocol):
    def create_source(
        self,
        *,
        tenant_id: UUID,
        portal_name: str,
        portal_key: str,
        base_url: str,
        allowed_domains: list[str],
        connector_config: dict[str, Any],
        crawl_policy: dict[str, Any],
    ) -> TenderSourceRecord: ...

    def get_source(self, tenant_id: UUID, source_id: UUID) -> TenderSourceRecord | None: ...

    def list_sources(self, tenant_id: UUID) -> list[TenderSourceRecord]: ...

    def upsert_tender(
        self,
        *,
        tenant_id: UUID,
        source_id: UUID | None,
        portal_id: str,
        title: str,
        authority: str | None,
        tender_reference: str,
        notice_url: str,
        publish_date: datetime | None,
        deadline: datetime | None,
        status: str,
        raw_metadata: dict[str, Any],
    ) -> tuple[TenderRecord, bool]: ...

    def get_tender_with_source(
        self, tenant_id: UUID, tender_id: UUID
    ) -> tuple[TenderRecord, TenderSourceRecord | None] | None: ...

    def list_tenders_paginated(
        self,
        tenant_id: UUID,
        *,
        status: str | None = None,
        portal_id: str | None = None,
        cursor: str | None = None,
        limit: int = 50,
    ) -> tuple[list[TenderRecord], str | None, bool]: ...


def _orm_to_source(src: TenderSource) -> TenderSourceRecord:
    return TenderSourceRecord(
        id=src.id,
        tenant_id=src.tenant_id,
        portal_name=src.portal_name,
        portal_key=src.portal_key,
        base_url=src.base_url,
        connector_config=dict(src.connector_config or {}),
        allowed_domains=list(src.allowed_domains or []),
        crawl_policy=dict(src.crawl_policy or {}),
        is_active=src.is_active,
        created_at=src.created_at,
        updated_at=src.updated_at,
    )


def _orm_to_tender(row: Tender) -> TenderRecord:
    return TenderRecord(
        id=row.id,
        tenant_id=row.tenant_id,
        source_id=row.source_id,
        portal_id=row.portal_id,
        title=row.title,
        authority=row.authority,
        tender_reference=row.tender_reference,
        notice_url=row.notice_url,
        publish_date=row.publish_date,
        deadline=row.deadline,
        status=row.status,
        raw_metadata=dict(row.raw_metadata or {}),
        first_seen_at=row.first_seen_at,
        last_crawled_at=row.last_crawled_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class SqlAlchemyTenderRepository:
    """SQLAlchemy 2.0 ORM repository for tender_sources and tenders."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_source(
        self,
        *,
        tenant_id: UUID,
        portal_name: str,
        portal_key: str,
        base_url: str,
        allowed_domains: list[str],
        connector_config: dict[str, Any],
        crawl_policy: dict[str, Any],
    ) -> TenderSourceRecord:
        existing = self._session.scalars(
            select(TenderSource).where(
                TenderSource.tenant_id == tenant_id,
                TenderSource.portal_key == portal_key,
            )
        ).first()

        now = datetime.now(UTC)
        if existing:
            existing.portal_name = portal_name
            existing.base_url = base_url
            existing.allowed_domains = list(allowed_domains)
            existing.connector_config = dict(connector_config)
            existing.crawl_policy = dict(crawl_policy)
            existing.updated_at = now
            self._session.flush()
            self._session.refresh(existing)
            return _orm_to_source(existing)

        src = TenderSource(
            tenant_id=tenant_id,
            portal_name=portal_name,
            portal_key=portal_key,
            base_url=base_url,
            allowed_domains=list(allowed_domains),
            connector_config=dict(connector_config),
            crawl_policy=dict(crawl_policy),
        )
        self._session.add(src)
        self._session.flush()
        self._session.refresh(src)
        return _orm_to_source(src)

    def get_source(self, tenant_id: UUID, source_id: UUID) -> TenderSourceRecord | None:
        src = self._session.scalars(
            select(TenderSource).where(
                TenderSource.tenant_id == tenant_id,
                TenderSource.id == source_id,
            )
        ).first()
        return _orm_to_source(src) if src else None

    def list_sources(self, tenant_id: UUID) -> list[TenderSourceRecord]:
        rows = self._session.scalars(
            select(TenderSource)
            .where(TenderSource.tenant_id == tenant_id)
            .order_by(TenderSource.created_at.desc())
        ).all()
        return [_orm_to_source(r) for r in rows]

    def upsert_tender(
        self,
        *,
        tenant_id: UUID,
        source_id: UUID | None,
        portal_id: str,
        title: str,
        authority: str | None,
        tender_reference: str,
        notice_url: str,
        publish_date: datetime | None,
        deadline: datetime | None,
        status: str,
        raw_metadata: dict[str, Any],
    ) -> tuple[TenderRecord, bool]:
        existing = self._session.scalars(
            select(Tender)
            .where(
                Tender.tenant_id == tenant_id,
                or_(
                    (Tender.portal_id == portal_id) & (Tender.tender_reference == tender_reference),
                    Tender.notice_url == notice_url,
                ),
            )
            .with_for_update()
        ).first()

        now = datetime.now(UTC)
        if existing:
            existing.source_id = source_id or existing.source_id
            existing.title = title
            existing.authority = authority or existing.authority
            existing.tender_reference = tender_reference
            existing.notice_url = notice_url
            existing.publish_date = publish_date or existing.publish_date
            existing.deadline = deadline or existing.deadline
            existing.status = status
            existing.raw_metadata = dict(raw_metadata)
            existing.last_crawled_at = now
            existing.updated_at = now
            self._session.flush()
            self._session.refresh(existing)
            return _orm_to_tender(existing), False

        row = Tender(
            tenant_id=tenant_id,
            source_id=source_id,
            portal_id=portal_id,
            title=title,
            authority=authority,
            tender_reference=tender_reference,
            notice_url=notice_url,
            publish_date=publish_date,
            deadline=deadline,
            status=status,
            raw_metadata=dict(raw_metadata),
            first_seen_at=now,
            last_crawled_at=now,
        )
        self._session.add(row)
        self._session.flush()
        self._session.refresh(row)
        return _orm_to_tender(row), True

    def get_tender_with_source(
        self, tenant_id: UUID, tender_id: UUID
    ) -> tuple[TenderRecord, TenderSourceRecord | None] | None:
        """Fetch a tender joined with its originating TenderSource."""
        stmt = (
            select(Tender, TenderSource)
            .outerjoin(TenderSource, Tender.source_id == TenderSource.id)
            .where(Tender.tenant_id == tenant_id, Tender.id == tender_id)
        )
        pair = self._session.execute(stmt).first()
        if not pair:
            return None
        tender_row, source_row = pair[0], pair[1]
        return _orm_to_tender(tender_row), (_orm_to_source(source_row) if source_row else None)

    def list_tenders_paginated(
        self,
        tenant_id: UUID,
        *,
        status: str | None = None,
        portal_id: str | None = None,
        cursor: str | None = None,
        limit: int = 50,
    ) -> tuple[list[TenderRecord], str | None, bool]:
        """Keyset-paginated tender listing ordered by (last_crawled_at DESC, id DESC)."""
        stmt = select(Tender).where(Tender.tenant_id == tenant_id)
        if status:
            stmt = stmt.where(Tender.status == status)
        if portal_id:
            stmt = stmt.where(Tender.portal_id == portal_id)
        if cursor:
            cursor_ts, cursor_id = decode_tender_cursor(cursor)
            stmt = stmt.where(tuple_(Tender.last_crawled_at, Tender.id) < (cursor_ts, cursor_id))

        stmt = stmt.order_by(Tender.last_crawled_at.desc(), Tender.id.desc()).limit(limit + 1)
        rows = list(self._session.scalars(stmt).all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        next_cursor = (
            encode_tender_cursor(page_rows[-1].last_crawled_at, page_rows[-1].id)
            if has_more and page_rows
            else None
        )
        return [_orm_to_tender(r) for r in page_rows], next_cursor, has_more
