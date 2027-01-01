from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.domain.models import (
    BidPacketRecord,
    CategoryMasterRecord,
    CompanyCertificateRecord,
    CrawlJobRecord,
    DocumentRecord,
    DocumentVersionRecord,
    EmailOtpChallengeRecord,
    OrganizationRecord,
    PortalRecord,
    SavedTenderSearchRecord,
    TenderBidDecisionRecord,
    TenderRecord,
    UserRecord,
    WebsiteLinkRecord,
)
from app.main import create_app
from app.modules.alerts.schemas import AlertItemOut, AlertsListOut
from app.modules.ask_ai.vector_repository import VectorChunkMatch
from app.modules.auth.repository import EmailAlreadyExistsError
from app.modules.categories.repository import normalize_keywords
from app.modules.eligibility.categorizer import DEFAULT_CATEGORY_SEEDS
from app.modules.eligibility.rules import (
    can_transition_job,
    decode_tender_cursor,
    encode_tender_cursor,
)
from app.modules.organizations.repository import apply_org_profile_updates
from app.modules.tenders.schemas import (
    BudgetBracketSummaryOut,
    CategorySummaryOut,
    PortalSummaryOut,
    TenderSummaryOut,
)
from app.modules.websites.connectors.base import SafeHttpClient
from app.shared.storage.object_store import LocalDiskObjectStorage

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


class InMemoryAuthRepository:
    """In-memory test double for organizations and users."""

    def __init__(self) -> None:
        self.users: dict[UUID, UserRecord] = {}
        self.organizations: dict[UUID, OrganizationRecord] = {}
        self.refresh_tokens: dict[str, tuple[UUID, datetime, bool]] = {}
        self.reset_tokens: dict[str, tuple[UUID, datetime, bool]] = {}
        self.otp_challenges: dict[UUID, dict[str, Any]] = {}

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

    def revoke_refresh_token(self, *, token_hash: str) -> None:
        stored = self.refresh_tokens.get(token_hash)
        if stored is not None and not stored[2]:
            self.refresh_tokens[token_hash] = (stored[0], stored[1], True)

    def create_password_reset_token(
        self, *, email: str, token_hash: str, expires_at: datetime
    ) -> UserRecord | None:
        user = self.get_user_by_email(email)
        if user is None or not user.is_active:
            return None
        self.reset_tokens[token_hash] = (user.id, expires_at, False)
        return user

    def reset_password_with_token(
        self, *, token_hash: str, new_password_hash: str
    ) -> UserRecord | None:
        stored = self.reset_tokens.get(token_hash)
        now = datetime.now(UTC)
        if stored is None or stored[2] or stored[1] <= now:
            return None
        user = self.users.get(stored[0])
        if user is None or not user.is_active:
            return None
        user.password_hash = new_password_hash
        user.last_password_changed_at = now
        user.updated_at = now
        self.reset_tokens[token_hash] = (stored[0], stored[1], True)
        for r_hash, (uid, exp, revoked) in list(self.refresh_tokens.items()):
            if uid == user.id and not revoked:
                self.refresh_tokens[r_hash] = (uid, exp, True)
        return user

    def record_failed_login_attempt(
        self,
        user_id: UUID,
        *,
        max_attempts: int,
        lockout_minutes: int,
    ) -> UserRecord | None:
        user = self.users.get(user_id)
        if user is None:
            return None
        now = datetime.now(UTC)
        if user.locked_until is not None and user.locked_until <= now:
            user.failed_login_attempts = 0
            user.locked_until = None
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= max_attempts:
            user.locked_until = now + timedelta(minutes=lockout_minutes)
        user.updated_at = now
        return user

    def clear_login_failures(self, organization_id: UUID, user_id: UUID) -> None:
        user = self.get_user_by_id(organization_id, user_id)
        if user is not None:
            user.failed_login_attempts = 0
            user.locked_until = None

    def create_email_otp_challenge(
        self,
        *,
        user: UserRecord,
        otp_hash: str,
        expires_at: datetime,
    ) -> EmailOtpChallengeRecord:
        now = datetime.now(UTC)
        for ch in self.otp_challenges.values():
            if ch["user_id"] == user.id and ch["used_at"] is None:
                ch["used_at"] = now
        cid = uuid4()
        self.otp_challenges[cid] = {
            "id": cid,
            "organization_id": user.organization_id,
            "user_id": user.id,
            "otp_hash": otp_hash,
            "attempt_count": 0,
            "expires_at": expires_at,
            "used_at": None,
            "created_at": now,
        }
        return EmailOtpChallengeRecord(
            id=cid,
            organization_id=user.organization_id,
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            expires_at=expires_at,
            attempt_count=0,
            created_at=now,
        )

    def verify_email_otp_challenge(
        self,
        *,
        challenge_id: UUID,
        otp_hash: str,
        max_attempts: int,
        lockout_minutes: int,
    ) -> tuple[str, UserRecord | None, int | None, int | None]:
        ch = self.otp_challenges.get(challenge_id)
        now = datetime.now(UTC)
        if ch is None or ch["used_at"] is not None or ch["expires_at"] <= now:
            return "expired_or_missing", None, None, None
        user = self.users.get(ch["user_id"])
        if user is None or not user.is_active:
            return "expired_or_missing", None, None, None
        if user.locked_until is not None and user.locked_until > now:
            return "locked", None, max(1, int((user.locked_until - now).total_seconds())), 0
        if user.locked_until is not None and user.locked_until <= now:
            user.failed_login_attempts = 0
            user.locked_until = None
        if ch["otp_hash"] != otp_hash:
            ch["attempt_count"] += 1
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= max_attempts or ch["attempt_count"] >= max_attempts:
                user.locked_until = now + timedelta(minutes=lockout_minutes)
                ch["used_at"] = now
                return "locked", None, lockout_minutes * 60, 0
            rem = max(0, max_attempts - max(user.failed_login_attempts, ch["attempt_count"]))
            return "invalid_otp", None, None, rem
        ch["used_at"] = now
        user.failed_login_attempts = 0
        user.locked_until = None
        user.email_verified_at = user.email_verified_at or now
        user.last_login_at = now
        user.updated_at = now
        return "verified", user, None, None

    def resend_email_otp_challenge(
        self,
        *,
        challenge_id: UUID,
        new_otp_hash: str,
        expires_at: datetime,
        cooldown_seconds: int = 30,
    ) -> tuple[str, EmailOtpChallengeRecord | None, int | None]:
        ch = self.otp_challenges.get(challenge_id)
        now = datetime.now(UTC)
        if ch is None or ch["used_at"] is not None or ch["expires_at"] <= now:
            return "not_found", None, None
        user = self.users.get(ch["user_id"])
        if user is None or not user.is_active:
            return "not_found", None, None
        if user.locked_until is not None and user.locked_until > now:
            return "locked", None, max(1, int((user.locked_until - now).total_seconds()))
        elapsed = (now - ch["created_at"]).total_seconds()
        if elapsed < cooldown_seconds:
            return "cooldown", None, max(1, int(cooldown_seconds - elapsed))
        ch["used_at"] = now
        return "ok", self.create_email_otp_challenge(
            user=user, otp_hash=new_otp_hash, expires_at=expires_at
        ), None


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
        saved_ids: set[UUID] | None = None
        ing_repo = getattr(self, "_ingestion_repo", None)
        if saved_only:
            saved_ids = set()
            if ing_repo is not None:
                latest_state: dict[UUID, str] = {}
                for log in ing_repo.activity_logs:
                    if log.get("organization_id") != organization_id:
                        continue
                    if user_id is not None and log.get("user_id") != user_id:
                        continue
                    tid = log.get("tender_id")
                    act = log.get("action")
                    if tid is not None and act in ("tender.saved", "tender.dismissed"):
                        latest_state[tid] = str(act)
                saved_ids = {tid for tid, act in latest_state.items() if act == "tender.saved"}

        q_l = q.strip().lower() if q and q.strip() else ""
        city_l = location_city.strip().lower() if location_city and location_city.strip() else ""
        rows = [
            t
            for t in self.tenders.values()
            if t.organization_id == organization_id
            and (status is None or t.status == status)
            and (portal_slug is None or t.portal_slug == portal_slug)
            and (category is None or t.category == category)
            and (location_state is None or t.location_state == location_state)
            and (not city_l or city_l in (t.location_city or "").lower())
            and (
                not q_l
                or q_l in t.title.lower()
                or q_l in t.reference_number.lower()
                or q_l in (t.issuing_authority or "").lower()
                or q_l in (t.location_city or "").lower()
                or q_l in (t.location_state or "").lower()
            )
            and (saved_ids is None or t.id in saved_ids)
            and (msme_exempt is None or t.is_msme_exempt is msme_exempt)
            and (max_emd_inr is None or t.emd_amount_inr is None or t.emd_amount_inr <= max_emd_inr)
            and (
                max_value_inr is None
                or t.estimated_value_inr is None
                or t.estimated_value_inr <= max_value_inr
            )
            and (
                deadline_from is None
                or (t.deadline_at is not None and t.deadline_at >= deadline_from)
            )
            and (
                deadline_to is None
                or (t.deadline_at is not None and t.deadline_at <= deadline_to)
            )
        ]
        if sort == "closing_soon":
            rows.sort(
                key=lambda r: (
                    r.deadline_at is None,
                    r.deadline_at or datetime.max.replace(tzinfo=UTC),
                )
            )
            has_more = len(rows) > limit
            return rows[:limit], None, has_more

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
        self.versions: dict[UUID, DocumentVersionRecord] = {}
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
        document_category: str = "notice",
        scan_confidence_score: float | None = None,
        requires_scan_review: bool = False,
        extracted_tender_summary: dict[str, Any] | None = None,
    ) -> tuple[DocumentRecord, UUID]:
        _ = parser_name
        existing = self.get_document_by_sha(organization_id, tender_id, sha256)
        ver_id = uuid4()
        now = datetime.now(UTC)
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
                created_at=now,
                chunk_count=0,
                version_number=1,
                document_category=document_category,
                scan_confidence_score=scan_confidence_score,
                requires_scan_review=requires_scan_review,
            )
            self.documents[existing.id] = existing
        else:
            existing.storage_path = storage_path
            existing.filename = filename
        next_ver_num = (
            max(
                (v.version_number for v in self.versions.values() if v.document_id == existing.id),
                default=0,
            )
            + 1
        )
        existing.version_number = next_ver_num
        existing.document_category = document_category
        existing.scan_confidence_score = scan_confidence_score
        existing.requires_scan_review = requires_scan_review
        self.version_owner[ver_id] = existing.id
        self.versions[ver_id] = DocumentVersionRecord(
            id=ver_id,
            organization_id=organization_id,
            document_id=existing.id,
            filename=existing.filename,
            version_number=next_ver_num,
            document_category=document_category,
            page_count=page_count,
            status="parsed",
            is_current=False,
            requires_scan_review=requires_scan_review,
            scan_confidence_score=scan_confidence_score,
            extracted_tender_summary=dict(extracted_tender_summary or {}),
            created_at=now,
        )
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
        for ver in self.versions.values():
            if ver.document_id == document_id:
                ver.is_current = ver.id == version_id
                if ver.id == version_id:
                    ver.page_count = page_count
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

    def get_document_page_excerpt(
        self,
        organization_id: UUID,
        document_id: UUID,
        *,
        page_number: int = 1,
    ) -> dict[str, Any] | None:
        doc = self.get_document(organization_id, document_id)
        if doc is None:
            return None
        ver = self.versions.get(doc.current_version_id) if doc.current_version_id else None
        rows = [
            ch
            for ch in self.chunks
            if ch["organization_id"] == organization_id
            and int(ch["page_number"]) == page_number
            and (
                ch["document_version_id"] == doc.current_version_id
                if doc.current_version_id is not None
                else ch["tender_id"] == doc.tender_id
            )
        ]
        sections = list(
            dict.fromkeys(str(ch["section_path"]) for ch in rows if ch.get("section_path"))
        )
        return {
            "document_id": doc.id,
            "filename": doc.filename,
            "version_number": ver.version_number if ver else doc.version_number,
            "document_category": ver.document_category if ver else doc.document_category,
            "page_number": page_number,
            "requires_scan_review": (
                ver.requires_scan_review if ver else doc.requires_scan_review
            ),
            "scan_confidence_score": (
                ver.scan_confidence_score if ver else doc.scan_confidence_score
            ),
            "sections": sections,
            "page_text": "\n\n".join(str(ch["content"]) for ch in rows if ch.get("content")),
        }


class InMemoryWorkflowRepository:
    """In-memory test double for decisions, company certificates, saved searches & version diffs."""

    def __init__(self, doc_repo: InMemoryDocumentRepository | None = None) -> None:
        self._doc_repo = doc_repo
        self.decisions: dict[tuple[UUID, UUID], TenderBidDecisionRecord] = {}
        self.certificates: dict[UUID, CompanyCertificateRecord] = {}
        self.saved_searches: dict[UUID, SavedTenderSearchRecord] = {}

    def upsert_decision(
        self,
        *,
        organization_id: UUID,
        tender_id: UUID,
        decided_by_user_id: UUID | None,
        bid_decision: str,
        decision_reason: str,
        portal_deadline_verified: bool,
        reviewed_document_version_id: UUID | None = None,
    ) -> TenderBidDecisionRecord:
        now = datetime.now(UTC)
        key = (organization_id, tender_id)
        existing = self.decisions.get(key)
        if existing is not None:
            existing.bid_decision = bid_decision
            existing.decision_reason = decision_reason
            existing.portal_deadline_verified = portal_deadline_verified
            existing.recheck_required = False
            if reviewed_document_version_id is not None:
                existing.reviewed_document_version_id = reviewed_document_version_id
            existing.decided_by_user_id = decided_by_user_id
            existing.updated_at = now
            return existing
        rec = TenderBidDecisionRecord(
            id=uuid4(),
            organization_id=organization_id,
            tender_id=tender_id,
            decided_by_user_id=decided_by_user_id,
            bid_decision=bid_decision,
            decision_reason=decision_reason,
            portal_deadline_verified=portal_deadline_verified,
            recheck_required=False,
            reviewed_document_version_id=reviewed_document_version_id,
            created_at=now,
            updated_at=now,
        )
        self.decisions[key] = rec
        return rec

    def get_decision(
        self, organization_id: UUID, tender_id: UUID
    ) -> TenderBidDecisionRecord | None:
        return self.decisions.get((organization_id, tender_id))

    def list_recheck_decisions(self, organization_id: UUID) -> list[TenderBidDecisionRecord]:
        return [
            d
            for d in self.decisions.values()
            if d.organization_id == organization_id and d.recheck_required
        ]

    def mark_tender_recheck_required(self, organization_id: UUID, tender_id: UUID) -> None:
        rec = self.decisions.get((organization_id, tender_id))
        if rec is not None:
            rec.recheck_required = True
            rec.updated_at = datetime.now(UTC)

    def clear_tender_recheck_required(
        self,
        organization_id: UUID,
        tender_id: UUID,
        *,
        reviewed_document_version_id: UUID | None = None,
    ) -> None:
        rec = self.decisions.get((organization_id, tender_id))
        if rec is not None:
            rec.recheck_required = False
            if reviewed_document_version_id is not None:
                rec.reviewed_document_version_id = reviewed_document_version_id
            rec.updated_at = datetime.now(UTC)

    def create_certificate(
        self,
        *,
        organization_id: UUID,
        uploaded_by_user_id: UUID | None,
        certificate_type: str,
        certificate_title: str,
        file_name: str,
        file_type: str,
        file_checksum: str,
        file_path: str,
        verification_status: str = "verified",
        review_notes: str | None = None,
        expires_at: datetime | None = None,
    ) -> CompanyCertificateRecord:
        now = datetime.now(UTC)
        rec = CompanyCertificateRecord(
            id=uuid4(),
            organization_id=organization_id,
            uploaded_by_user_id=uploaded_by_user_id,
            certificate_type=certificate_type,
            certificate_title=certificate_title,
            file_name=file_name,
            file_type=file_type,
            file_checksum=file_checksum,
            file_path=file_path,
            verification_status=verification_status,
            review_notes=review_notes,
            expires_at=expires_at,
            created_at=now,
            updated_at=now,
        )
        self.certificates[rec.id] = rec
        return rec

    def list_certificates(self, organization_id: UUID) -> list[CompanyCertificateRecord]:
        return sorted(
            [c for c in self.certificates.values() if c.organization_id == organization_id],
            key=lambda c: c.created_at,
            reverse=True,
        )

    def get_certificate(
        self, organization_id: UUID, certificate_id: UUID
    ) -> CompanyCertificateRecord | None:
        rec = self.certificates.get(certificate_id)
        return rec if rec and rec.organization_id == organization_id else None

    def update_certificate_status(
        self,
        organization_id: UUID,
        certificate_id: UUID,
        *,
        verification_status: str,
        review_notes: str | None = None,
    ) -> CompanyCertificateRecord | None:
        rec = self.get_certificate(organization_id, certificate_id)
        if rec is None:
            return None
        rec.verification_status = verification_status
        if review_notes is not None:
            rec.review_notes = review_notes
        rec.updated_at = datetime.now(UTC)
        return rec

    def delete_certificate(self, organization_id: UUID, certificate_id: UUID) -> bool:
        rec = self.get_certificate(organization_id, certificate_id)
        if rec is None:
            return False
        del self.certificates[certificate_id]
        return True

    def create_saved_search(
        self,
        *,
        organization_id: UUID,
        user_id: UUID | None,
        search_name: str,
        search_filters: dict[str, Any],
        alerts_enabled: bool = True,
    ) -> SavedTenderSearchRecord:
        rec = SavedTenderSearchRecord(
            id=uuid4(),
            organization_id=organization_id,
            user_id=user_id,
            search_name=search_name,
            search_filters=dict(search_filters),
            alerts_enabled=alerts_enabled,
            created_at=datetime.now(UTC),
        )
        self.saved_searches[rec.id] = rec
        return rec

    def list_saved_searches(self, organization_id: UUID) -> list[SavedTenderSearchRecord]:
        return sorted(
            [s for s in self.saved_searches.values() if s.organization_id == organization_id],
            key=lambda s: s.created_at,
            reverse=True,
        )

    def delete_saved_search(self, organization_id: UUID, search_id: UUID) -> bool:
        rec = self.saved_searches.get(search_id)
        if rec is None or rec.organization_id != organization_id:
            return False
        del self.saved_searches[search_id]
        return True

    def list_tender_versions(
        self, organization_id: UUID, tender_id: UUID
    ) -> list[DocumentVersionRecord]:
        if self._doc_repo is None:
            return []
        tender_doc_ids = {
            d.id
            for d in self._doc_repo.documents.values()
            if d.organization_id == organization_id and d.tender_id == tender_id
        }
        return sorted(
            [v for v in self._doc_repo.versions.values() if v.document_id in tender_doc_ids],
            key=lambda v: (v.created_at, v.version_number),
        )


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
    tender_repo._ingestion_repo = ingestion_repo  # type: ignore[attr-defined]
    app.state.auth_repo = auth_repo
    app.state.org_repo = InMemoryOrgRepository(auth_repo)
    app.state.tender_repo = tender_repo
    app.state.ingestion_repo = ingestion_repo
    app.state.reporting_repo = InMemoryReportingRepository(tender_repo, ingestion_repo, auth_repo)
    app.state.website_repo = InMemoryWebsiteRepository()
    app.state.category_repo = InMemoryCategoryRepository()
    doc_repo = InMemoryDocumentRepository()
    app.state.document_repo = doc_repo
    app.state.workflow_repo = InMemoryWorkflowRepository(doc_repo)
    app.state.bid_repo = InMemoryBidRepository()
    app.state.vector_repo = InMemoryVectorRepository(doc_repo)
    def _test_embed(texts: list[str]) -> list[list[float]]:
        return [[0.01] * 768 for _ in texts]

    app.state.object_storage = LocalDiskObjectStorage(tmp_path / "storage")
    app.state.embed_fn = _test_embed
    app.state.query_embed_fn = _test_embed
    app.state.http_client = SafeHttpClient(resolver=public_dns_resolver)
    with TestClient(app) as client:
        yield client
