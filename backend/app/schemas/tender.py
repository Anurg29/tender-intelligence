from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl


class DiscoveredListingRef(BaseModel):
    """Reference to a discovered tender listing from a portal page."""

    notice_url: HttpUrl
    title_hint: str | None = None
    portal_reference_hint: str | None = None
    raw_html_snippet: str | None = None


class TenderNormalized(BaseModel):
    """Canonical tender record produced by any TenderConnector or API import."""

    portal_id: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=500)
    authority: str | None = Field(default=None, max_length=300)
    tender_reference: str = Field(min_length=1, max_length=160)
    notice_url: HttpUrl
    publish_date: datetime | None = None
    deadline: datetime | None = None
    status: Literal["open", "closed", "cancelled", "amended", "unknown"] = "open"
    document_links: list[HttpUrl] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    raw_metadata: dict[str, Any] = Field(default_factory=dict)


class TenderCreate(BaseModel):
    """API request body to manually create or import a tender."""

    portal_id: str = Field(min_length=1, max_length=120)
    source_id: UUID | None = None
    title: str = Field(min_length=1, max_length=500)
    authority: str | None = Field(default=None, max_length=300)
    tender_reference: str | None = Field(default=None, max_length=160)
    notice_url: HttpUrl
    publish_date: datetime | None = None
    deadline: datetime | None = None
    status: Literal["open", "closed", "cancelled", "amended", "unknown"] = "open"
    document_links: list[HttpUrl] = Field(default_factory=list)
    raw_metadata: dict[str, Any] = Field(default_factory=dict)


class TenderOut(BaseModel):
    """API response model for a tender."""

    id: UUID
    tenant_id: UUID
    source_id: UUID | None
    portal_id: str
    title: str
    authority: str | None
    tender_reference: str
    notice_url: str
    publish_date: datetime | None
    deadline: datetime | None
    status: str
    raw_metadata: dict[str, Any]
    first_seen_at: datetime
    last_crawled_at: datetime
    created_at: datetime
    updated_at: datetime


class TenderDetailOut(TenderOut):
    """Tender response enriched with joined TenderSource metadata."""

    source_portal_name: str | None = None
    source_base_url: str | None = None


class TenderListOut(BaseModel):
    items: list[TenderOut]
    next_cursor: str | None = None
    has_more: bool = False
    limit: int


class PortalSummaryOut(BaseModel):
    portal_id: str
    total: int
    open_count: int


class TenderSummaryOut(BaseModel):
    """Aggregated reporting metrics across a tenant's tenders."""

    total_tenders: int
    open_count: int
    closed_count: int
    amended_count: int
    cancelled_count: int
    closing_within_7_days: int
    latest_crawled_at: datetime | None = None
    by_portal: list[PortalSummaryOut] = Field(default_factory=list)


class TenderSourceCreate(BaseModel):
    """API request body to register a permitted tender portal source."""

    portal_name: str = Field(min_length=1, max_length=200)
    portal_key: str = Field(min_length=1, max_length=100, pattern=r"^[a-z0-9_-]+$")
    base_url: HttpUrl
    allowed_domains: list[str] = Field(min_length=1)
    connector_config: dict[str, Any] = Field(default_factory=dict)
    crawl_policy: dict[str, Any] = Field(default_factory=dict)


class TenderSourceOut(BaseModel):
    id: UUID
    tenant_id: UUID
    portal_name: str
    portal_key: str
    base_url: str
    allowed_domains: list[str]
    connector_config: dict[str, Any]
    crawl_policy: dict[str, Any]
    is_active: bool
    created_at: datetime
    updated_at: datetime
