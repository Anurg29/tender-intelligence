from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import func, or_, select, tuple_
from sqlalchemy.orm import Session

from app.domain.models import PortalRecord, TenderRecord
from app.modules.eligibility.rules import decode_tender_cursor, encode_tender_cursor
from app.shared.database.models import ActivityLog, Portal, Tender


class TenderRepositoryProtocol(Protocol):
    def create_portal(
        self,
        *,
        organization_id: UUID,
        created_by_user_id: UUID | None,
        name: str,
        slug: str,
        listing_url: str,
        allowed_domains: list[str],
        scraper_config: dict[str, Any],
        crawl_limits: dict[str, Any],
    ) -> PortalRecord: ...

    def get_portal(self, organization_id: UUID, portal_id: UUID) -> PortalRecord | None: ...

    def list_portals(self, organization_id: UUID) -> list[PortalRecord]: ...

    def upsert_tender(
        self,
        *,
        organization_id: UUID,
        portal_id: UUID | None,
        created_by_user_id: UUID | None,
        portal_slug: str,
        title: str,
        issuing_authority: str | None,
        reference_number: str,
        tender_url: str,
        published_at: datetime | None,
        deadline_at: datetime | None,
        status: str,
        extra_data: dict[str, Any],
        category: str = "general",
        location_state: str | None = None,
        location_city: str | None = None,
        estimated_value_inr: int | None = None,
        emd_amount_inr: int | None = None,
        is_msme_exempt: bool = False,
    ) -> tuple[TenderRecord, bool]: ...

    def get_tender_with_portal(
        self, organization_id: UUID, tender_id: UUID
    ) -> tuple[TenderRecord, PortalRecord | None] | None: ...

    def list_tenders_paginated(
        self,
        organization_id: UUID,
        *,
        status: str | None = None,
        portal_slug: str | None = None,
        category: str | None = None,
        location_state: str | None = None,
        location_city: str | None = None,
        q: str | None = None,
        saved_only: bool | None = None,
        user_id: UUID | None = None,
        sort: str = "recent",
        msme_exempt: bool | None = None,
        max_emd_inr: int | None = None,
        max_value_inr: int | None = None,
        deadline_from: datetime | None = None,
        deadline_to: datetime | None = None,
        cursor: str | None = None,
        limit: int = 50,
    ) -> tuple[list[TenderRecord], str | None, bool]: ...


def _orm_to_portal(portal: Portal) -> PortalRecord:
    return PortalRecord(
        id=portal.id,
        organization_id=portal.organization_id,
        created_by_user_id=portal.created_by_user_id,
        name=portal.name,
        slug=portal.slug,
        listing_url=portal.listing_url,
        scraper_config=dict(portal.scraper_config or {}),
        allowed_domains=list(portal.allowed_domains or []),
        crawl_limits=dict(portal.crawl_limits or {}),
        is_active=portal.is_active,
        created_at=portal.created_at,
        updated_at=portal.updated_at,
    )


def _orm_to_tender(row: Tender) -> TenderRecord:
    return TenderRecord(
        id=row.id,
        organization_id=row.organization_id,
        portal_id=row.portal_id,
        created_by_user_id=row.created_by_user_id,
        portal_slug=row.portal_slug,
        category=row.category,
        location_state=row.location_state,
        location_city=row.location_city,
        estimated_value_inr=row.estimated_value_inr,
        emd_amount_inr=row.emd_amount_inr,
        is_msme_exempt=row.is_msme_exempt,
        title=row.title,
        issuing_authority=row.issuing_authority,
        reference_number=row.reference_number,
        tender_url=row.tender_url,
        published_at=row.published_at,
        deadline_at=row.deadline_at,
        status=row.status,
        extra_data=dict(row.extra_data or {}),
        first_seen_at=row.first_seen_at,
        last_crawled_at=row.last_crawled_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class SqlAlchemyTenderRepository:
    """SQLAlchemy 2.0 ORM repository for portals and tenders."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_portal(
        self,
        *,
        organization_id: UUID,
        created_by_user_id: UUID | None,
        name: str,
        slug: str,
        listing_url: str,
        allowed_domains: list[str],
        scraper_config: dict[str, Any],
        crawl_limits: dict[str, Any],
    ) -> PortalRecord:
        existing = self._session.scalars(
            select(Portal).where(
                Portal.organization_id == organization_id,
                Portal.slug == slug,
            )
        ).first()

        now = datetime.now(UTC)
        if existing:
            existing.name = name
            existing.listing_url = listing_url
            existing.allowed_domains = list(allowed_domains)
            existing.scraper_config = dict(scraper_config)
            existing.crawl_limits = dict(crawl_limits)
            existing.updated_at = now
            self._session.flush()
            self._session.refresh(existing)
            return _orm_to_portal(existing)

        portal = Portal(
            organization_id=organization_id,
            created_by_user_id=created_by_user_id,
            name=name,
            slug=slug,
            listing_url=listing_url,
            allowed_domains=list(allowed_domains),
            scraper_config=dict(scraper_config),
            crawl_limits=dict(crawl_limits),
        )
        self._session.add(portal)
        self._session.flush()
        self._session.refresh(portal)
        return _orm_to_portal(portal)

    def get_portal(self, organization_id: UUID, portal_id: UUID) -> PortalRecord | None:
        portal = self._session.scalars(
            select(Portal).where(
                Portal.organization_id == organization_id,
                Portal.id == portal_id,
            )
        ).first()
        return _orm_to_portal(portal) if portal else None

    def list_portals(self, organization_id: UUID) -> list[PortalRecord]:
        rows = self._session.scalars(
            select(Portal)
            .where(Portal.organization_id == organization_id)
            .order_by(Portal.created_at.desc())
        ).all()
        return [_orm_to_portal(r) for r in rows]

    def upsert_tender(
        self,
        *,
        organization_id: UUID,
        portal_id: UUID | None,
        created_by_user_id: UUID | None,
        portal_slug: str,
        title: str,
        issuing_authority: str | None,
        reference_number: str,
        tender_url: str,
        published_at: datetime | None,
        deadline_at: datetime | None,
        status: str,
        extra_data: dict[str, Any],
        category: str = "general",
        location_state: str | None = None,
        location_city: str | None = None,
        estimated_value_inr: int | None = None,
        emd_amount_inr: int | None = None,
        is_msme_exempt: bool = False,
    ) -> tuple[TenderRecord, bool]:
        existing = self._session.scalars(
            select(Tender)
            .where(
                Tender.organization_id == organization_id,
                or_(
                    (Tender.portal_slug == portal_slug)
                    & (Tender.reference_number == reference_number),
                    Tender.tender_url == tender_url,
                ),
            )
            .with_for_update()
        ).first()

        now = datetime.now(UTC)
        if existing:
            existing.portal_id = portal_id or existing.portal_id
            existing.category = category if category != "general" else existing.category
            existing.location_state = location_state or existing.location_state
            existing.location_city = location_city or existing.location_city
            if estimated_value_inr is not None:
                existing.estimated_value_inr = estimated_value_inr
            if emd_amount_inr is not None:
                existing.emd_amount_inr = emd_amount_inr
            existing.is_msme_exempt = bool(existing.is_msme_exempt or is_msme_exempt)
            existing.title = title
            existing.issuing_authority = issuing_authority or existing.issuing_authority
            existing.reference_number = reference_number
            existing.tender_url = tender_url
            existing.published_at = published_at or existing.published_at
            existing.deadline_at = deadline_at or existing.deadline_at
            existing.status = status
            existing.extra_data = dict(extra_data)
            existing.last_crawled_at = now
            existing.updated_at = now
            self._session.flush()
            self._session.refresh(existing)
            return _orm_to_tender(existing), False

        row = Tender(
            organization_id=organization_id,
            portal_id=portal_id,
            created_by_user_id=created_by_user_id,
            portal_slug=portal_slug,
            category=category,
            location_state=location_state,
            location_city=location_city,
            estimated_value_inr=estimated_value_inr,
            emd_amount_inr=emd_amount_inr,
            is_msme_exempt=is_msme_exempt,
            title=title,
            issuing_authority=issuing_authority,
            reference_number=reference_number,
            tender_url=tender_url,
            published_at=published_at,
            deadline_at=deadline_at,
            status=status,
            extra_data=dict(extra_data),
            first_seen_at=now,
            last_crawled_at=now,
        )
        self._session.add(row)
        self._session.flush()
        self._session.refresh(row)
        return _orm_to_tender(row), True

    def get_tender_with_portal(
        self, organization_id: UUID, tender_id: UUID
    ) -> tuple[TenderRecord, PortalRecord | None] | None:
        """Fetch a tender joined with its originating Portal."""
        stmt = (
            select(Tender, Portal)
            .outerjoin(Portal, Tender.portal_id == Portal.id)
            .where(Tender.organization_id == organization_id, Tender.id == tender_id)
        )
        pair = self._session.execute(stmt).first()
        if not pair:
            return None
        tender_row, portal_row = pair[0], pair[1]
        return _orm_to_tender(tender_row), (_orm_to_portal(portal_row) if portal_row else None)

    def list_tenders_paginated(
        self,
        organization_id: UUID,
        *,
        status: str | None = None,
        portal_slug: str | None = None,
        category: str | None = None,
        location_state: str | None = None,
        location_city: str | None = None,
        q: str | None = None,
        saved_only: bool | None = None,
        user_id: UUID | None = None,
        sort: str = "recent",
        msme_exempt: bool | None = None,
        max_emd_inr: int | None = None,
        max_value_inr: int | None = None,
        deadline_from: datetime | None = None,
        deadline_to: datetime | None = None,
        cursor: str | None = None,
        limit: int = 50,
    ) -> tuple[list[TenderRecord], str | None, bool]:
        """Keyset-paginated tender listing with search, shortlist, category and MSME filters."""
        stmt = select(Tender).where(Tender.organization_id == organization_id)
        if status:
            stmt = stmt.where(Tender.status == status)
        if portal_slug:
            stmt = stmt.where(Tender.portal_slug == portal_slug)
        if category:
            stmt = stmt.where(Tender.category == category)
        if location_state:
            stmt = stmt.where(Tender.location_state == location_state)
        if location_city:
            stmt = stmt.where(Tender.location_city.ilike(f"%{location_city.strip()}%"))
        if q and q.strip():
            term = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    Tender.title.ilike(term),
                    Tender.reference_number.ilike(term),
                    Tender.issuing_authority.ilike(term),
                    Tender.location_city.ilike(term),
                    Tender.location_state.ilike(term),
                )
            )
        if saved_only:
            saved_actions = ("tender.saved", "tender.dismissed")
            latest_saved_stmt = (
                select(
                    ActivityLog.tender_id.label("tid"),
                    func.max(ActivityLog.created_at).label("max_ts"),
                )
                .where(
                    ActivityLog.organization_id == organization_id,
                    ActivityLog.tender_id.is_not(None),
                    ActivityLog.action.in_(saved_actions),
                )
            )
            if user_id is not None:
                latest_saved_stmt = latest_saved_stmt.where(ActivityLog.user_id == user_id)
            latest_saved_subq = latest_saved_stmt.group_by(ActivityLog.tender_id).subquery()

            active_saved_ids = select(ActivityLog.tender_id).join(
                latest_saved_subq,
                (ActivityLog.tender_id == latest_saved_subq.c.tid)
                & (ActivityLog.created_at == latest_saved_subq.c.max_ts),
            ).where(ActivityLog.action == "tender.saved")
            stmt = stmt.where(Tender.id.in_(active_saved_ids))

        if msme_exempt is not None:
            stmt = stmt.where(Tender.is_msme_exempt.is_(msme_exempt))
        if max_emd_inr is not None:
            stmt = stmt.where(
                or_(Tender.emd_amount_inr.is_(None), Tender.emd_amount_inr <= max_emd_inr)
            )
        if max_value_inr is not None:
            stmt = stmt.where(
                or_(
                    Tender.estimated_value_inr.is_(None),
                    Tender.estimated_value_inr <= max_value_inr,
                )
            )
        if deadline_from is not None:
            stmt = stmt.where(Tender.deadline_at >= deadline_from)
        if deadline_to is not None:
            stmt = stmt.where(Tender.deadline_at <= deadline_to)
        if sort == "closing_soon":
            stmt = stmt.order_by(
                Tender.deadline_at.asc().nullslast(),
                Tender.last_crawled_at.desc(),
                Tender.id.desc(),
            ).limit(limit + 1)
            rows = list(self._session.scalars(stmt).all())
            has_more = len(rows) > limit
            return [_orm_to_tender(r) for r in rows[:limit]], None, has_more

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
