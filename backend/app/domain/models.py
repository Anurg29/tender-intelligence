from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID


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
    password_hash: str
    role: str
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime
    updated_at: datetime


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
