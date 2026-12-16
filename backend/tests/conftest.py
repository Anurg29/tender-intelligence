from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.connectors.base import SafeHttpClient
from app.core.config import Settings
from app.domain.categorizer import DEFAULT_CATEGORY_SEEDS
from app.domain.models import (
    BidPacketRecord,
    CategoryMasterRecord,
    CrawlJobRecord,
    DocumentRecord,
    OrganizationRecord,
    PortalRecord,
    TenderRecord,
    UserRecord,
    WebsiteLinkRecord,
)
from app.domain.rules import can_transition_job, decode_tender_cursor, encode_tender_cursor
from app.main import create_app
from app.repositories.auth_repo import EmailAlreadyExistsError
from app.repositories.category_repo import normalize_keywords
from app.repositories.org_repo import apply_org_profile_updates
from app.repositories.vector_repo import VectorChunkMatch
from app.schemas.alerts import AlertItemOut, AlertsListOut
from app.schemas.tender import (
    BudgetBracketSummaryOut,
    CategorySummaryOut,
    PortalSummaryOut,
    TenderSummaryOut,
)
from app.storage.object_store import LocalDiskObjectStorage

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


class InMemoryAuthRepository:
    """In-memory test double for organizations and users."""

    def __init__(self) -> None:
        self.users: dict[UUID, UserRecord] = {}
        self.organizations: dict[UUID, OrganizationRecord] = {}
        self.refresh_tokens: dict[str, tuple[UUID, datetime, bool]] = {}

    def ensure_org(self, org_id: UUID, name: str = "Test Organization") -> OrganizationRecord:
        if org_id not in self.organizations:
            now = datetime.now(UTC)
            self.organizations[org_id] = OrganizationRecord(
                id=org_id,
                name=name,
                business_categories=[],
                preferred_states=[],
                annual_turnover_inr=None,
                is_msme_registered=False,
                max_emd_inr=None,
                created_at=now,
                updated_at=now,
            )
        return self.organizations[org_id]

    def register_user_with_organization(
        self,
        *,
        email: str,
        full_name: str,
        password_hash: str,
        organization_name: str | None,
    ) -> UserRecord:
        for existing in self.users.values():
            if existing.email == email:
                raise EmailAlreadyExistsError("An account with this email already exists.")
        org_id = uuid4()
        self.ensure_org(org_id, (organization_name or f"{full_name}'s Organization").strip())
        now = datetime.now(UTC)
        user = UserRecord(
            id=uuid4(),
            organization_id=org_id,
            email=email,
            full_name=full_name,
            phone_number=None,
            job_title=None,
            password_hash=password_hash,
            role="admin",
            is_active=True,
            last_login_at=None,
            created_at=now,
            updated_at=now,
        )
        self.users[user.id] = user
        return user

    def get_user_by_email(self, email: str) -> UserRecord | None:
        for user in self.users.values():
            if user.email == email:
                return user
        return None

    def get_user_by_id(self, organization_id: UUID, user_id: UUID) -> UserRecord | None:
        user = self.users.get(user_id)
        if user and user.organization_id == organization_id:
            return user
        return None

    def record_login(self, organization_id: UUID, user_id: UUID) -> UserRecord:
        user = self.users.get(user_id)
        if not user or user.organization_id != organization_id:
            raise LookupError("User not found.")
        now = datetime.now(UTC)
        user.last_login_at = now
        user.updated_at = now
        return user

    def update_profile(
        self,
        organization_id: UUID,
        user_id: UUID,
        *,
        full_name: str | None,
        phone_number: str | None,
        job_title: str | None,
        preferred_language: str | None,
        notification_preferences: dict[str, bool] | None,
    ) -> UserRecord:
        user = self.get_user_by_id(organization_id, user_id)
        if not user:
            raise LookupError("User not found.")
        if full_name is not None:
            user.full_name = full_name.strip()
        if phone_number is not None:
            user.phone_number = phone_number.strip() or None
        if job_title is not None:
            user.job_title = job_title.strip() or None
        if preferred_language is not None:
            user.preferred_language = preferred_language.strip().lower()
        if notification_preferences is not None:
            user.notification_preferences = dict(notification_preferences)
        user.updated_at = datetime.now(UTC)
        return user

    def create_refresh_token(
        self, *, user: UserRecord, token_hash: str, expires_at: datetime
    ) -> None:
        self.refresh_tokens[token_hash] = (user.id, expires_at, False)

    def rotate_refresh_token(
        self, *, token_hash: str, replacement_hash: str, replacement_expires_at: datetime
    ) -> UserRecord | None:
        stored = self.refresh_tokens.get(token_hash)
        if stored is None or stored[2] or stored[1] <= datetime.now(UTC):
            return None
        user = self.users.get(stored[0])
        if user is None or not user.is_active:
            return None
        self.refresh_tokens[token_hash] = (stored[0], stored[1], True)
        self.refresh_tokens[replacement_hash] = (user.id, replacement_expires_at, False)
        return user


class InMemoryTenderRepository:
    """In-memory test double enforcing uniqueness, joins, and keyset rules."""

    def __init__(self) -> None:
        self.portals: dict[UUID, PortalRecord] = {}
        self.tenders: dict[UUID, TenderRecord] = {}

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
        now = datetime.now(UTC)
        for portal in self.portals.values():
            if portal.organization_id == organization_id and portal.slug == slug:
                portal.name = name
                portal.listing_url = listing_url
                portal.allowed_domains = list(allowed_domains)
                portal.scraper_config = dict(scraper_config)
                portal.crawl_limits = dict(crawl_limits)
                portal.updated_at = now
                return portal

        portal = PortalRecord(
            id=uuid4(),
            organization_id=organization_id,
            created_by_user_id=created_by_user_id,
            name=name,
            slug=slug,
            listing_url=listing_url,
            scraper_config=dict(scraper_config),
            allowed_domains=list(allowed_domains),
            crawl_limits=dict(crawl_limits),
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        self.portals[portal.id] = portal
        return portal

    def get_portal(self, organization_id: UUID, portal_id: UUID) -> PortalRecord | None:
        portal = self.portals.get(portal_id)
        if portal and portal.organization_id == organization_id:
            return portal
        return None

    def list_portals(self, organization_id: UUID) -> list[PortalRecord]:
        return [p for p in self.portals.values() if p.organization_id == organization_id]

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
        now = datetime.now(UTC)
        for existing in self.tenders.values():
            if existing.organization_id != organization_id:
                continue
            same_ref = (
                existing.portal_slug == portal_slug
                and existing.reference_number == reference_number
            )
            same_url = existing.tender_url == tender_url
            if same_ref or same_url:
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
                return existing, False

        rec = TenderRecord(
            id=uuid4(),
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
            created_at=now,
            updated_at=now,
        )
        self.tenders[rec.id] = rec
        return rec, True

    def get_tender_with_portal(
        self, organization_id: UUID, tender_id: UUID
    ) -> tuple[TenderRecord, PortalRecord | None] | None:
        rec = self.tenders.get(tender_id)
        if not rec or rec.organization_id != organization_id:
            return None
        portal = self.portals.get(rec.portal_id) if rec.portal_id else None
        return rec, portal

    def list_tenders_paginated(
        self,
        organization_id: UUID,
        *,
        status: str | None = None,
        portal_slug: str | None = None,
        category: str | None = None,
        location_state: str | None = None,
        msme_exempt: bool | None = None,
        max_emd_inr: int | None = None,
        max_value_inr: int | None = None,
        cursor: str | None = None,
        limit: int = 50,
    ) -> tuple[list[TenderRecord], str | None, bool]:
        rows = [
            t
            for t in self.tenders.values()
            if t.organization_id == organization_id
            and (status is None or t.status == status)
            and (portal_slug is None or t.portal_slug == portal_slug)
            and (category is None or t.category == category)
            and (location_state is None or t.location_state == location_state)
            and (msme_exempt is None or t.is_msme_exempt is msme_exempt)
            and (max_emd_inr is None or t.emd_amount_inr is None or t.emd_amount_inr <= max_emd_inr)
            and (
                max_value_inr is None
                or t.estimated_value_inr is None
                or t.estimated_value_inr <= max_value_inr
            )
        ]
        rows.sort(key=lambda r: (r.last_crawled_at, r.id), reverse=True)
        if cursor:
            cursor_ts, cursor_id = decode_tender_cursor(cursor)
            rows = [r for r in rows if (r.last_crawled_at, r.id) < (cursor_ts, cursor_id)]
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = (
            encode_tender_cursor(page[-1].last_crawled_at, page[-1].id)
            if has_more and page
            else None
        )
        return page, next_cursor, has_more


class InMemoryIngestionRepository:
    """In-memory test double for crawl_jobs and activity_logs."""

    def __init__(self) -> None:
        self.jobs: dict[UUID, CrawlJobRecord] = {}
        self.activity_logs: list[dict[str, Any]] = []

    def create_or_get_job(
        self,
        *,
        organization_id: UUID,
        portal_id: UUID | None,
        triggered_by_user_id: UUID | None,
        job_type: str,
        idempotency_key: str,
    ) -> tuple[CrawlJobRecord, bool]:
        for job in self.jobs.values():
            if job.organization_id == organization_id and job.idempotency_key == idempotency_key:
                return job, False

        job = CrawlJobRecord(
            id=uuid4(),
            organization_id=organization_id,
            portal_id=portal_id,
            triggered_by_user_id=triggered_by_user_id,
            job_type=job_type,
            idempotency_key=idempotency_key,
            status="queued",
            retry_count=0,
            stats={"discovered": 0, "created": 0, "updated": 0, "failed": 0},
            created_at=datetime.now(UTC),
        )
        self.jobs[job.id] = job
        return job, True

    def update_job_status(
        self,
        *,
        organization_id: UUID,
        job_id: UUID,
        next_status: str,
        stats: dict[str, int] | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> CrawlJobRecord:
        job = self.jobs.get(job_id)
        if not job or job.organization_id != organization_id:
            raise LookupError(f"Job {job_id} not found.")
        if not can_transition_job(job.status, next_status):
            raise ValueError(f"Invalid transition {job.status} -> {next_status}")
        now = datetime.now(UTC)
        job.status = next_status
        if next_status == "running":
            job.retry_count += 1
            job.started_at = now
        if next_status in ("succeeded", "failed", "permanently_failed"):
            job.finished_at = now
        if stats is not None:
            job.stats = dict(stats)
        job.error_code = error_code
        job.error_message = error_message
        return job

    def get_job(self, organization_id: UUID, job_id: UUID) -> CrawlJobRecord | None:
        job = self.jobs.get(job_id)
        if job and job.organization_id == organization_id:
            return job
        return None

    def log_activity(
        self,
        *,
        organization_id: UUID,
        user_id: UUID | None,
        action: str,
        entity_type: str,
        entity_id: UUID | None,
        tender_id: UUID | None = None,
        portal_id: UUID | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.activity_logs.append(
            {
                "organization_id": organization_id,
                "user_id": user_id,
                "tender_id": tender_id,
                "portal_id": portal_id,
                "action": action,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "details": details or {},
            }
        )


class InMemoryOrgRepository:
    """In-memory test double for organization MSME profile updates."""

    def __init__(self, auth_repo: InMemoryAuthRepository) -> None:
        self._auth_repo = auth_repo

    def get_organization(self, organization_id: UUID) -> OrganizationRecord | None:
        return self._auth_repo.organizations.get(organization_id)

    def update_profile(
        self,
        organization_id: UUID,
        *,
        name: str | None = None,
        business_categories: list[str] | None = None,
        preferred_states: list[str] | None = None,
        annual_turnover_inr: int | None = None,
        is_msme_registered: bool | None = None,
        max_emd_inr: int | None = None,
        organization_tier: str | None = None,
        gst_number: str | None = None,
        pan_number: str | None = None,
        udyam_number: str | None = None,
        registered_address: str | None = None,
        signatory_name: str | None = None,
        signatory_designation: str | None = None,
        contact_email: str | None = None,
        contact_phone: str | None = None,
        registered_city: str | None = None,
        registered_state: str | None = None,
        registered_postal_code: str | None = None,
        registered_country: str | None = None,
        website_url: str | None = None,
        organization_size: str | None = None,
        business_description: str | None = None,
        certifications: list[str] | None = None,
        past_projects: list[dict[str, Any]] | None = None,
    ) -> OrganizationRecord:
        org = self._auth_repo.ensure_org(organization_id)
        apply_org_profile_updates(
            org,
            name=name,
            business_categories=business_categories,
            preferred_states=preferred_states,
            annual_turnover_inr=annual_turnover_inr,
            is_msme_registered=is_msme_registered,
            max_emd_inr=max_emd_inr,
            organization_tier=organization_tier,
            gst_number=gst_number,
            pan_number=pan_number,
            udyam_number=udyam_number,
            registered_address=registered_address,
            signatory_name=signatory_name,
            signatory_designation=signatory_designation,
            contact_email=contact_email,
            contact_phone=contact_phone,
            registered_city=registered_city,
            registered_state=registered_state,
            registered_postal_code=registered_postal_code,
            registered_country=registered_country,
            website_url=website_url,
            organization_size=organization_size,
            business_description=business_description,
            certifications=certifications,
            past_projects=past_projects,
        )
        return org


class InMemoryReportingRepository:
    """In-memory reporting & MSME + activity-driven suggestion test double."""

    def __init__(
        self,
        tender_repo: InMemoryTenderRepository,
        ingestion_repo: InMemoryIngestionRepository,
        auth_repo: InMemoryAuthRepository | None = None,
    ) -> None:
        self._tender_repo = tender_repo
        self._ingestion_repo = ingestion_repo
        self._auth_repo = auth_repo

    def get_tender_summary(self, organization_id: UUID) -> TenderSummaryOut:
        rows = [
            t for t in self._tender_repo.tenders.values() if t.organization_id == organization_id
        ]
        now = datetime.now(UTC)
        horizon = now + timedelta(days=7)
        by_portal_map: dict[str, list[TenderRecord]] = {}
        by_cat_map: dict[str, list[TenderRecord]] = {}
        for row in rows:
            by_portal_map.setdefault(row.portal_slug, []).append(row)
            by_cat_map.setdefault(row.category, []).append(row)

        by_portal = [
            PortalSummaryOut(
                portal_slug=slug,
                total=len(items),
                open_count=sum(1 for i in items if i.status == "open"),
            )
            for slug, items in sorted(by_portal_map.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        ]
        by_category = [
            CategorySummaryOut(
                category=cat,
                total=len(items),
                open_count=sum(1 for i in items if i.status == "open"),
                msme_exempt_count=sum(1 for i in items if i.is_msme_exempt),
            )
            for cat, items in sorted(by_cat_map.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        ]
        bracket_meta = (
            ("under_25l", "Under ₹25 Lakh (Micro/Small)"),
            ("25l_to_1cr", "₹25 Lakh – ₹1 Cr"),
            ("1cr_to_10cr", "₹1 Cr – ₹10 Cr"),
            ("above_10cr", "Above ₹10 Cr"),
            ("unspecified", "Value Unspecified"),
        )
        by_bracket_map: dict[str, list[TenderRecord]] = {}
        for row in rows:
            val = row.estimated_value_inr
            if val is None:
                key = "unspecified"
            elif val < 2_500_000:
                key = "under_25l"
            elif val < 10_000_000:
                key = "25l_to_1cr"
            elif val < 100_000_000:
                key = "1cr_to_10cr"
            else:
                key = "above_10cr"
            by_bracket_map.setdefault(key, []).append(row)

        by_budget_bracket = [
            BudgetBracketSummaryOut(
                bracket_key=key,
                label=label,
                total=len(by_bracket_map[key]),
                msme_exempt_count=sum(1 for i in by_bracket_map[key] if i.is_msme_exempt),
            )
            for key, label in bracket_meta
            if key in by_bracket_map
        ]

        return TenderSummaryOut(
            total_tenders=len(rows),
            open_count=sum(1 for r in rows if r.status == "open"),
            closed_count=sum(1 for r in rows if r.status == "closed"),
            amended_count=sum(1 for r in rows if r.status == "amended"),
            cancelled_count=sum(1 for r in rows if r.status == "cancelled"),
            closing_within_7_days=sum(
                1
                for r in rows
                if r.status == "open"
                and r.deadline_at is not None
                and now <= r.deadline_at <= horizon
            ),
            msme_exempt_count=sum(1 for r in rows if r.is_msme_exempt),
            latest_crawled_at=max((r.last_crawled_at for r in rows), default=None),
            by_portal=by_portal,
            by_category=by_category,
            by_budget_bracket=by_budget_bracket,
        )

    def get_suggested_tenders(
        self,
        *,
        organization_id: UUID,
        user_id: UUID | None,
        limit: int = 10,
    ) -> list[tuple[TenderRecord, int, str]]:
        org_profile = (
            self._auth_repo.organizations.get(organization_id) if self._auth_repo else None
        )
        auth_scores: dict[str, int] = {}
        portal_scores: dict[str, int] = {}
        cat_scores: dict[str, int] = {}
        excluded: set[UUID] = set()

        for act in self._ingestion_repo.activity_logs:
            if act["organization_id"] != organization_id or user_id is None:
                continue
            if act["user_id"] != user_id:
                continue
            tid = act["tender_id"]
            if tid and act["action"] in ("tender.viewed", "tender.saved", "tender.dismissed"):
                excluded.add(tid)
            if tid and act["action"] in ("tender.viewed", "tender.saved"):
                tender = self._tender_repo.tenders.get(tid)
                if tender:
                    w = 3 if act["action"] == "tender.saved" else 1
                    if tender.issuing_authority:
                        auth_scores[tender.issuing_authority] = (
                            auth_scores.get(tender.issuing_authority, 0) + w
                        )
                    portal_scores[tender.portal_slug] = (
                        portal_scores.get(tender.portal_slug, 0) + w
                    )
                    cat_scores[tender.category] = cat_scores.get(tender.category, 0) + w

        scored: list[tuple[TenderRecord, int, str]] = []
        for t in self._tender_repo.tenders.values():
            if t.organization_id != organization_id or t.status != "open" or t.id in excluded:
                continue
            a_sc = auth_scores.get(t.issuing_authority or "", 0)
            p_sc = portal_scores.get(t.portal_slug, 0)
            c_sc = cat_scores.get(t.category, 0)
            profile_cat = bool(org_profile and t.category in org_profile.business_categories)
            profile_state = bool(
                org_profile
                and t.location_state
                and t.location_state in org_profile.preferred_states
            )
            profile_msme = bool(org_profile and org_profile.is_msme_registered and t.is_msme_exempt)
            profile_emd = bool(
                org_profile
                and org_profile.max_emd_inr is not None
                and t.emd_amount_inr is not None
                and t.emd_amount_inr <= org_profile.max_emd_inr
            )
            total_score = (
                a_sc * 2
                + p_sc
                + c_sc * 2
                + (5 if profile_cat else 0)
                + (3 if profile_state else 0)
                + (4 if profile_msme else 0)
                + (2 if profile_emd else 0)
            )
            if profile_cat and profile_msme:
                reason = f"Matches your category ({t.category}) + MSME EMD Exempt"
            elif profile_cat:
                reason = f"Matches your category: {t.category}"
            elif profile_msme:
                reason = "MSME EMD Exempt opportunity"
            elif a_sc > 0:
                reason = f"Matches authority: {t.issuing_authority}"
            elif c_sc > 0:
                reason = f"Matches viewed category: {t.category}"
            elif p_sc > 0:
                reason = f"Matches active portal: {t.portal_slug}"
            else:
                reason = "Recent open tender"
            scored.append((t, total_score, reason))

        scored.sort(key=lambda item: (item[1], item[0].last_crawled_at), reverse=True)
        return scored[:limit]

    def get_alerts(self, organization_id: UUID, *, limit: int = 20) -> AlertsListOut:
        now = datetime.now(UTC)
        horizon = now + timedelta(days=7)
        items: list[AlertItemOut] = []
        for t in self._tender_repo.tenders.values():
            if (
                t.organization_id == organization_id
                and t.status == "open"
                and t.deadline_at is not None
                and now <= t.deadline_at <= horizon
            ):
                items.append(
                    AlertItemOut(
                        id=f"deadline:{t.id}",
                        kind="deadline",
                        severity="warning",
                        title=f"Upcoming Deadline: {t.title}",
                        detail=f"Ref {t.reference_number}",
                        tender_id=t.id,
                        created_at=t.deadline_at,
                    )
                )
        for idx, act in enumerate(self._ingestion_repo.activity_logs):
            if act["organization_id"] == organization_id and act["action"] in (
                "website.updated",
                "document.uploaded",
                "bid.generated",
                "crawl.succeeded",
            ):
                items.append(
                    AlertItemOut(
                        id=f"act:{idx}:{act.get('entity_id')}",
                        kind="sync" if act["action"] == "website.updated" else "activity",
                        severity="warning" if act["action"] == "website.updated" else "info",
                        title=str(act["action"]).replace(".", " ").title(),
                        detail=str(act["action"]),
                        tender_id=act["tender_id"],
                        created_at=now,
                    )
                )
        items.sort(key=lambda x: x.created_at, reverse=True)
        trimmed = items[:limit]
        return AlertsListOut(items=trimmed, total=len(trimmed))


class InMemoryWebsiteRepository:
    """In-memory test double for website_links and atomic index swaps."""

    def __init__(self) -> None:
        self.links: dict[UUID, WebsiteLinkRecord] = {}
        self.versions: dict[UUID, list[dict[str, Any]]] = {}
        self.chunks: list[dict[str, Any]] = []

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
        now = datetime.now(UTC)
        for existing in self.links.values():
            if existing.organization_id == organization_id and existing.website_url == website_url:
                existing.name = name
                existing.allowed_domains = list(allowed_domains)
                existing.scraper_config = dict(scraper_config)
                existing.sync_interval_hours = sync_interval_hours
                existing.updated_at = now
                return existing

        rec = WebsiteLinkRecord(
            id=uuid4(),
            organization_id=organization_id,
            portal_id=portal_id,
            tender_id=tender_id,
            created_by_user_id=created_by_user_id,
            name=name,
            website_url=website_url,
            allowed_domains=list(allowed_domains),
            scraper_config=dict(scraper_config),
            sync_interval_hours=sync_interval_hours,
            is_active=True,
            last_fetched_at=None,
            next_fetch_at=now,
            last_content_hash=None,
            last_status="pending",
            last_error=None,
            created_at=now,
            updated_at=now,
        )
        self.links[rec.id] = rec
        return rec

    def get_website_link(self, organization_id: UUID, website_id: UUID) -> WebsiteLinkRecord | None:
        rec = self.links.get(website_id)
        if rec and rec.organization_id == organization_id:
            return rec
        return None

    def list_website_links(self, organization_id: UUID) -> list[WebsiteLinkRecord]:
        return [r for r in self.links.values() if r.organization_id == organization_id]

    def list_due_website_links(
        self, *, organization_id: UUID | None = None, limit: int = 50
    ) -> list[WebsiteLinkRecord]:
        now = datetime.now(UTC)
        due = [
            r
            for r in self.links.values()
            if r.is_active
            and r.next_fetch_at <= now
            and (organization_id is None or r.organization_id == organization_id)
        ]
        return due[:limit]

    def attach_tender_id(self, organization_id: UUID, website_id: UUID, tender_id: UUID) -> None:
        rec = self.get_website_link(organization_id, website_id)
        if rec:
            rec.tender_id = tender_id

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
        rec = self.get_website_link(organization_id, website_id)
        if not rec:
            raise LookupError("WebsiteLink not found")
        now = datetime.now(UTC)
        rec.last_fetched_at = now
        rec.next_fetch_at = now + timedelta(hours=sync_interval_hours)
        rec.last_status = last_status
        rec.last_error = last_error
        if last_content_hash is not None:
            rec.last_content_hash = last_content_hash
        rec.updated_at = now
        return rec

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
        for c in self.chunks:
            if c["tender_id"] == tender_id and c["source_url"] == source_url:
                c["is_current"] = False
        ver_id = uuid4()
        self.versions.setdefault(tender_id, []).append(
            {"id": ver_id, "sha256": sha256, "source_url": source_url, "is_current": True}
        )
        for chunk, vec in zip(chunks, embeddings, strict=True):
            self.chunks.append(
                {
                    "organization_id": organization_id,
                    "tender_id": tender_id,
                    "document_version_id": ver_id,
                    "source_url": source_url,
                    "content": chunk["content"],
                    "embedding": vec,
                    "is_current": True,
                }
            )
        return ver_id, len(chunks)


class InMemoryCategoryRepository:
    """In-memory test double for the DB category_master table."""

    def __init__(self) -> None:
        now = datetime.now(UTC)
        self.categories: dict[str, CategoryMasterRecord] = {
            seed.slug: CategoryMasterRecord(
                id=uuid4(),
                slug=seed.slug,
                display_name=seed.display_name,
                description=seed.description,
                keywords=list(seed.keywords),
                is_active=True,
                sort_order=seed.sort_order,
                created_at=now,
                updated_at=now,
            )
            for seed in DEFAULT_CATEGORY_SEEDS
        }

    def list_categories(self, *, active_only: bool = True) -> list[CategoryMasterRecord]:
        items = list(self.categories.values())
        if active_only:
            items = [c for c in items if c.is_active]
        items.sort(key=lambda c: (c.sort_order, c.slug))
        return items

    def get_keyword_map(self) -> dict[str, tuple[str, ...]]:
        return {
            c.slug: tuple(c.keywords)
            for c in self.list_categories(active_only=True)
            if c.keywords
        }

    def upsert_category(
        self,
        *,
        slug: str,
        display_name: str,
        description: str | None = None,
        keywords: list[str] | None = None,
        is_active: bool = True,
        sort_order: int = 100,
    ) -> tuple[CategoryMasterRecord, bool]:
        key = slug.strip().lower()
        cleaned = normalize_keywords(keywords)
        now = datetime.now(UTC)
        existing = self.categories.get(key)
        if existing is not None:
            existing.display_name = display_name.strip()
            existing.description = description.strip() if description else None
            existing.keywords = cleaned
            existing.is_active = is_active
            existing.sort_order = sort_order
            existing.updated_at = now
            return existing, False
        rec = CategoryMasterRecord(
            id=uuid4(),
            slug=key,
            display_name=display_name.strip(),
            description=description.strip() if description else None,
            keywords=cleaned,
            is_active=is_active,
            sort_order=sort_order,
            created_at=now,
            updated_at=now,
        )
        self.categories[key] = rec
        return rec, True


class InMemoryDocumentRepository:
    """In-memory test double for large PDF upload, versioning, and chunk queries."""

    def __init__(self) -> None:
        self.documents: dict[UUID, DocumentRecord] = {}
        self.version_owner: dict[UUID, UUID] = {}
        self.chunks: list[dict[str, Any]] = []

    def get_document(self, organization_id: UUID, document_id: UUID) -> DocumentRecord | None:
        doc = self.documents.get(document_id)
        if doc and doc.organization_id == organization_id:
            return doc
        return None

    def get_document_by_sha(
        self, organization_id: UUID, tender_id: UUID, sha256: str
    ) -> DocumentRecord | None:
        for doc in self.documents.values():
            if (
                doc.organization_id == organization_id
                and doc.tender_id == tender_id
                and doc.sha256 == sha256
            ):
                return doc
        return None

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
    ) -> tuple[DocumentRecord, UUID]:
        _ = (parser_name, page_count)
        existing = self.get_document_by_sha(organization_id, tender_id, sha256)
        ver_id = uuid4()
        if existing is None:
            existing = DocumentRecord(
                id=uuid4(),
                organization_id=organization_id,
                tender_id=tender_id,
                uploaded_by_user_id=uploaded_by_user_id,
                filename=filename,
                mime_type=mime_type,
                sha256=sha256,
                storage_path=storage_path,
                current_version_id=None,
                created_at=datetime.now(UTC),
                chunk_count=0,
            )
            self.documents[existing.id] = existing
        else:
            existing.storage_path = storage_path
        self.version_owner[ver_id] = existing.id
        return existing, ver_id

    def append_chunk_batch(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        document_version_id: UUID,
        chunks: list[dict[str, Any]],
        embeddings: list[list[float]],
    ) -> int:
        _ = embeddings
        for ch in chunks:
            self.chunks.append(
                {
                    "id": str(uuid4()),
                    "organization_id": organization_id,
                    "tender_id": tender_id,
                    "document_version_id": document_version_id,
                    "page_number": int(ch.get("page_number", 1)),
                    "section_path": ch.get("section_path"),
                    "content": str(ch["content"]),
                    "is_current": False,
                }
            )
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
        _ = (organization_id, tender_id, page_count)
        for ch in self.chunks:
            if self.version_owner[ch["document_version_id"]] == document_id:
                ch["is_current"] = ch["document_version_id"] == version_id
        doc = self.documents[document_id]
        doc.current_version_id = version_id
        doc.chunk_count = sum(
            1
            for ch in self.chunks
            if ch["document_version_id"] == version_id and ch["is_current"]
        )
        return doc

    def retire_document(
        self, *, organization_id: UUID, tender_id: UUID, document_id: UUID
    ) -> None:
        _ = (organization_id, tender_id)
        for ch in self.chunks:
            if self.version_owner[ch["document_version_id"]] == document_id:
                ch["is_current"] = False
        self.documents[document_id].current_version_id = None
        self.documents[document_id].chunk_count = 0

    def list_documents(
        self, organization_id: UUID, *, tender_id: UUID | None = None
    ) -> list[DocumentRecord]:
        return [
            d
            for d in self.documents.values()
            if d.organization_id == organization_id
            and (tender_id is None or d.tender_id == tender_id)
        ]

    def list_tender_chunks(
        self, organization_id: UUID, tender_id: UUID, *, limit: int = 250
    ) -> list[dict[str, Any]]:
        rows = [
            ch
            for ch in self.chunks
            if ch["organization_id"] == organization_id
            and ch["tender_id"] == tender_id
            and ch["is_current"]
        ]
        return rows[:limit]


class InMemoryBidRepository:
    """In-memory test double for structured bid_packets."""

    def __init__(self) -> None:
        self.packets: dict[tuple[UUID, UUID], BidPacketRecord] = {}

    def upsert_bid_packet(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        created_by_user_id: UUID | None,
        organization_tier: str,
        required_documents: list[dict[str, Any]],
        generated_sections: dict[str, Any],
        completeness_score: int,
        status: str = "draft",
    ) -> BidPacketRecord:
        now = datetime.now(UTC)
        key = (organization_id, tender_id)
        existing = self.packets.get(key)
        if existing is not None:
            existing.organization_tier = organization_tier
            existing.required_documents = list(required_documents)
            existing.generated_sections = dict(generated_sections)
            existing.completeness_score = completeness_score
            existing.status = status
            existing.updated_at = now
            return existing
        rec = BidPacketRecord(
            id=uuid4(),
            organization_id=organization_id,
            tender_id=tender_id,
            created_by_user_id=created_by_user_id,
            organization_tier=organization_tier,
            required_documents=list(required_documents),
            generated_sections=dict(generated_sections),
            completeness_score=completeness_score,
            status=status,
            created_at=now,
            updated_at=now,
        )
        self.packets[key] = rec
        return rec

    def get_bid_packet(self, organization_id: UUID, tender_id: UUID) -> BidPacketRecord | None:
        return self.packets.get((organization_id, tender_id))


class InMemoryVectorRepository:
    """In-memory hybrid lexical/chunk search double backed by InMemoryDocumentRepository."""

    def __init__(self, doc_repo: InMemoryDocumentRepository) -> None:
        self._doc_repo = doc_repo

    def hybrid_search_rrf(
        self,
        *,
        organization_id: UUID,
        query_text: str,
        query_embedding: list[float],
        tender_id: UUID | None = None,
        dense_k: int = 30,
        fts_k: int = 30,
        final_k: int = 20,
        rrf_k: int = 60,
        current_only: bool = True,
    ) -> list[VectorChunkMatch]:
        _ = (query_embedding, dense_k, fts_k, rrf_k)
        terms = {w.lower().strip("?.,") for w in query_text.split() if len(w) > 2}
        matches: list[VectorChunkMatch] = []
        for ch in self._doc_repo.chunks:
            if ch["organization_id"] != organization_id:
                continue
            if current_only and not ch["is_current"]:
                continue
            if tender_id is not None and ch["tender_id"] != tender_id:
                continue
            text_l = str(ch["content"]).lower()
            overlap = sum(1 for t in terms if t in text_l)
            score = 0.02 + 0.03 * overlap
            matches.append(
                VectorChunkMatch(
                    id=UUID(str(ch["id"])),
                    tender_id=ch["tender_id"],
                    document_version_id=ch["document_version_id"],
                    page_number=int(ch["page_number"]),
                    section_path=ch["section_path"],
                    content=str(ch["content"]),
                    metadata={},
                    score=score,
                )
            )
        matches.sort(key=lambda m: m.score, reverse=True)
        return matches[:final_k]


def public_dns_resolver(host: str, _port: int | None) -> list[str]:
    if host in {"127.0.0.1", "localhost"}:
        return ["127.0.0.1"]
    if host == "metadata.internal":
        return ["169.254.169.254"]
    return ["93.184.216.34"]


@pytest.fixture()
def sample_portal_html() -> str:
    return (FIXTURES_DIR / "sample_portal_listing.html").read_text(encoding="utf-8")


@pytest.fixture()
def test_client(tmp_path: Path) -> Iterator[TestClient]:
    settings = Settings(
        app_env="test",
        database_url="",
        supabase_jwt_secret="test-secret-minimum-32-bytes-long-1234",
        allow_dev_auth_bypass=True,
        local_storage_dir=str(tmp_path / "storage"),
        pdf_index_batch_size=8,
    )
    app = create_app(settings)
    auth_repo = InMemoryAuthRepository()
    tender_repo = InMemoryTenderRepository()
    ingestion_repo = InMemoryIngestionRepository()
    app.state.auth_repo = auth_repo
    app.state.org_repo = InMemoryOrgRepository(auth_repo)
    app.state.tender_repo = tender_repo
    app.state.ingestion_repo = ingestion_repo
    app.state.reporting_repo = InMemoryReportingRepository(tender_repo, ingestion_repo, auth_repo)
    app.state.website_repo = InMemoryWebsiteRepository()
    app.state.category_repo = InMemoryCategoryRepository()
    doc_repo = InMemoryDocumentRepository()
    app.state.document_repo = doc_repo
    app.state.bid_repo = InMemoryBidRepository()
    app.state.vector_repo = InMemoryVectorRepository(doc_repo)
    app.state.object_storage = LocalDiskObjectStorage(tmp_path / "storage")
    app.state.embed_fn = lambda texts: [[0.01] * 768 for _ in texts]
    app.state.query_embed_fn = lambda texts: [[0.01] * 768 for _ in texts]
    app.state.http_client = SafeHttpClient(resolver=public_dns_resolver)
    with TestClient(app) as client:
        yield client
