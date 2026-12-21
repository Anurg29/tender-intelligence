from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass(slots=True)
class OrganizationRecord:
    id: UUID
    name: str
    business_categories: list[str]
    preferred_states: list[str]
    annual_turnover_inr: int | None
    is_msme_registered: bool
    max_emd_inr: int | None
    created_at: datetime
    updated_at: datetime
    organization_tier: str = "msme"
    gst_number: str | None = None
    pan_number: str | None = None
    udyam_number: str | None = None
    registered_address: str | None = None
    signatory_name: str | None = None
    signatory_designation: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    certifications: list[str] = field(default_factory=list)
    past_projects: list[dict[str, Any]] = field(default_factory=list)
    registered_city: str | None = None
    registered_state: str | None = None
    registered_postal_code: str | None = None
    registered_country: str = "IN"
    website_url: str | None = None
    organization_size: str | None = None
    business_description: str | None = None
    primary_contact_user_id: UUID | None = None
    profile_completed_at: datetime | None = None


@dataclass(slots=True)
class PortalRecord:
    id: UUID
    organization_id: UUID
    created_by_user_id: UUID | None
    name: str
    slug: str
    listing_url: str
    scraper_config: dict[str, Any]
    allowed_domains: list[str]
    crawl_limits: dict[str, Any]
    is_active: bool
    created_at: datetime
    updated_at: datetime


@dataclass(slots=True)
class TenderRecord:
    id: UUID
    organization_id: UUID
    portal_id: UUID | None
    created_by_user_id: UUID | None
    portal_slug: str
    category: str
    location_state: str | None
    location_city: str | None
    estimated_value_inr: int | None
    emd_amount_inr: int | None
    is_msme_exempt: bool
    title: str
    issuing_authority: str | None
    reference_number: str
    tender_url: str
    published_at: datetime | None
    deadline_at: datetime | None
    status: str
    extra_data: dict[str, Any]
    first_seen_at: datetime
    last_crawled_at: datetime
    created_at: datetime
    updated_at: datetime


@dataclass(slots=True)
class CrawlJobRecord:
    id: UUID
    organization_id: UUID
    portal_id: UUID | None
    triggered_by_user_id: UUID | None
    job_type: str
    idempotency_key: str
    status: str
    retry_count: int
    stats: dict[str, int] = field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime | None = None


@dataclass(slots=True)
class UserRecord:
    id: UUID
    organization_id: UUID
    email: str
    full_name: str
    phone_number: str | None
    job_title: str | None
    password_hash: str
    role: str
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime
    updated_at: datetime
    preferred_language: str = "en"
    notification_preferences: dict[str, Any] = field(default_factory=dict)
    avatar_storage_path: str | None = None
    email_verified_at: datetime | None = None
    last_password_changed_at: datetime | None = None
    mfa_enabled: bool = False
    failed_login_attempts: int = 0
    locked_until: datetime | None = None


@dataclass(slots=True)
class EmailOtpChallengeRecord:
    id: UUID
    organization_id: UUID
    user_id: UUID
    email: str
    full_name: str
    expires_at: datetime
    attempt_count: int = 0
    created_at: datetime | None = None


@dataclass(slots=True)
class WebsiteLinkRecord:
    id: UUID
    organization_id: UUID
    portal_id: UUID | None
    tender_id: UUID | None
    created_by_user_id: UUID | None
    name: str
    website_url: str
    allowed_domains: list[str]
    scraper_config: dict[str, Any]
    sync_interval_hours: int
    is_active: bool
    last_fetched_at: datetime | None
    next_fetch_at: datetime
    last_content_hash: str | None
    last_status: str
    last_error: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(slots=True)
class CategoryMasterRecord:
    id: UUID
    slug: str
    display_name: str
    description: str | None
    keywords: list[str]
    is_active: bool
    sort_order: int
    created_at: datetime
    updated_at: datetime


@dataclass(slots=True)
class DocumentRecord:
    id: UUID
    organization_id: UUID
    tender_id: UUID
    uploaded_by_user_id: UUID | None
    filename: str
    mime_type: str
    sha256: str
    storage_path: str
    current_version_id: UUID | None
    created_at: datetime
    chunk_count: int = 0
    version_number: int = 1
    document_category: str = "notice"
    scan_confidence_score: float | None = None
    requires_scan_review: bool = False


@dataclass(slots=True)
class DocumentVersionRecord:
    id: UUID
    organization_id: UUID
    document_id: UUID
    filename: str
    version_number: int
    document_category: str
    page_count: int
    status: str
    is_current: bool
    requires_scan_review: bool
    scan_confidence_score: float | None
    extracted_tender_summary: dict[str, Any]
    created_at: datetime


@dataclass(slots=True)
class BidPacketRecord:
    id: UUID
    organization_id: UUID
    tender_id: UUID
    created_by_user_id: UUID | None
    organization_tier: str
    required_documents: list[dict[str, Any]]
    generated_sections: dict[str, Any]
    completeness_score: int
    status: str
    created_at: datetime
    updated_at: datetime


@dataclass(slots=True)
class TenderBidDecisionRecord:
    id: UUID
    organization_id: UUID
    tender_id: UUID
    decided_by_user_id: UUID | None
    bid_decision: str
    decision_reason: str
    portal_deadline_verified: bool
    recheck_required: bool
    reviewed_document_version_id: UUID | None
    created_at: datetime
    updated_at: datetime


@dataclass(slots=True)
class CompanyCertificateRecord:
    id: UUID
    organization_id: UUID
    uploaded_by_user_id: UUID | None
    certificate_type: str
    certificate_title: str
    file_name: str
    file_type: str
    file_checksum: str
    file_path: str
    verification_status: str
    review_notes: str | None
    expires_at: datetime | None
    created_at: datetime
    updated_at: datetime


@dataclass(slots=True)
class SavedTenderSearchRecord:
    id: UUID
    organization_id: UUID
    user_id: UUID | None
    search_name: str
    search_filters: dict[str, Any]
    alerts_enabled: bool
    created_at: datetime


@dataclass(slots=True)
class ProcessingJobRecord:
    id: UUID
    organization_id: UUID
    tender_id: UUID | None
    document_id: UUID | None
    document_version_id: UUID | None
    job_type: str
    idempotency_key: str
    job_status: str
    progress_stage: str
    progress_percent: int
    payload: dict[str, Any]
    attempt_count: int
    max_attempts: int
    next_run_at: datetime
    locked_by: str | None
    locked_at: datetime | None
    heartbeat_at: datetime | None
    lease_expires_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime
