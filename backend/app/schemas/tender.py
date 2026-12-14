from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl


class DiscoveredListingRef(BaseModel):
    """Reference to a discovered tender listing from a portal page."""

    tender_url: HttpUrl
    title_hint: str | None = None
    reference_hint: str | None = None
    raw_html_snippet: str | None = None


class TenderNormalized(BaseModel):
    """Canonical tender record produced by any TenderConnector or API import."""

    portal_slug: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=500)
    issuing_authority: str | None = Field(default=None, max_length=300)
    reference_number: str = Field(min_length=1, max_length=160)
    tender_url: HttpUrl
    published_at: datetime | None = None
    deadline_at: datetime | None = None
    status: Literal["open", "closed", "cancelled", "amended", "unknown"] = "open"
    document_links: list[HttpUrl] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    extra_data: dict[str, Any] = Field(default_factory=dict)


class TenderCreate(BaseModel):
    """API request body to manually create or import a tender."""

    portal_slug: str = Field(min_length=1, max_length=120)
    portal_id: UUID | None = None
    title: str = Field(min_length=1, max_length=500)
    issuing_authority: str | None = Field(default=None, max_length=300)
    reference_number: str | None = Field(default=None, max_length=160)
    tender_url: HttpUrl
    published_at: datetime | None = None
    deadline_at: datetime | None = None
    status: Literal["open", "closed", "cancelled", "amended", "unknown"] = "open"
    document_links: list[HttpUrl] = Field(default_factory=list)
    extra_data: dict[str, Any] = Field(default_factory=dict)


class TenderOut(BaseModel):
    """API response model for a tender."""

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


class TenderDetailOut(TenderOut):
    """Tender response enriched with joined Portal metadata."""

    portal_name: str | None = None
    portal_listing_url: str | None = None


class TenderListOut(BaseModel):
    items: list[TenderOut]
    next_cursor: str | None = None
    has_more: bool = False
    limit: int


class PortalSummaryOut(BaseModel):
    portal_slug: str
    total: int
    open_count: int


class TenderSummaryOut(BaseModel):
    """Aggregated reporting metrics across an organization's tenders."""

    total_tenders: int
    open_count: int
    closed_count: int
    amended_count: int
    cancelled_count: int
    closing_within_7_days: int
    latest_crawled_at: datetime | None = None
    by_portal: list[PortalSummaryOut] = Field(default_factory=list)


class TenderActivityCreate(BaseModel):
    """Explicit user interaction event stored in activity_logs for recommendations."""

    action: Literal["viewed", "saved", "dismissed"]
    details: dict[str, Any] = Field(default_factory=dict)


class TenderSuggestionOut(BaseModel):
    tender: TenderOut
    score: int
    reason: str


class TenderSuggestionsListOut(BaseModel):
    items: list[TenderSuggestionOut]


class PortalCreate(BaseModel):
    """API request body to register a permitted tender portal."""

    name: str = Field(min_length=1, max_length=200)
    slug: str = Field(min_length=1, max_length=100, pattern=r"^[a-z0-9_-]+$")
    listing_url: HttpUrl
    allowed_domains: list[str] = Field(min_length=1)
    scraper_config: dict[str, Any] = Field(default_factory=dict)
    crawl_limits: dict[str, Any] = Field(default_factory=dict)


class PortalOut(BaseModel):
    id: UUID
    organization_id: UUID
    created_by_user_id: UUID | None
    name: str
    slug: str
    listing_url: str
    allowed_domains: list[str]
    scraper_config: dict[str, Any]
    crawl_limits: dict[str, Any]
    is_active: bool
    created_at: datetime
    updated_at: datetime
