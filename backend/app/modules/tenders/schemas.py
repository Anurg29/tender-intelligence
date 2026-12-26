from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl

from app.shared.schemas.query import BaseQueryParameters


class DiscoveredListingRef(BaseModel):
    """Reference to a discovered tender listing from a portal page."""

    tender_url: HttpUrl
    title_hint: str | None = None
    reference_hint: str | None = None
    raw_html_snippet: str | None = None


class TenderNormalized(BaseModel):
    """Canonical tender record produced by any TenderConnector or API import."""

    portal_slug: str = Field(min_length=1, max_length=120)
    category: str = Field(default="general", min_length=1, max_length=80)
    location_state: str | None = Field(default=None, max_length=120)
    location_city: str | None = Field(default=None, max_length=120)
    estimated_value_inr: int | None = Field(default=None, ge=0)
    emd_amount_inr: int | None = Field(default=None, ge=0)
    is_msme_exempt: bool = False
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
    category: str | None = Field(default=None, min_length=1, max_length=80)
    location_state: str | None = Field(default=None, max_length=120)
    location_city: str | None = Field(default=None, max_length=120)
    estimated_value_inr: int | None = Field(default=None, ge=0)
    emd_amount_inr: int | None = Field(default=None, ge=0)
    is_msme_exempt: bool | None = None
    title: str = Field(min_length=1, max_length=500)
    issuing_authority: str | None = Field(default=None, max_length=300)
    reference_number: str | None = Field(default=None, max_length=160)
    tender_url: HttpUrl
    published_at: datetime | None = None
    deadline_at: datetime | None = None
    status: Literal["open", "closed", "cancelled", "amended", "unknown"] = "open"
    document_links: list[HttpUrl] = Field(default_factory=list)
    extra_data: dict[str, Any] = Field(default_factory=dict)


class TenderBulkCreate(BaseModel):
    """API request body to create or idempotently update multiple tenders."""

    items: list[TenderCreate] = Field(min_length=1, max_length=500)


class TenderBulkItemError(BaseModel):
    """Per-item error details when a bulk import item fails."""

    index: int
    reference_number: str | None = None
    error: str


class TenderBulkCreateOut(BaseModel):
    """Summary and results returned by bulk tender import."""

    total: int
    created: int
    updated: int
    failed: int
    items: list["TenderOut"]
    errors: list[TenderBulkItemError] = Field(default_factory=list)


class TenderOut(BaseModel):
    """API response model for a tender."""

    id: UUID
    organization_id: UUID
    portal_id: UUID | None
    created_by_user_id: UUID | None
    portal_slug: str
    category: str
    location_state: str | None = None
    location_city: str | None = None
    estimated_value_inr: int | None = None
    emd_amount_inr: int | None = None
    is_msme_exempt: bool = False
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


class TenderQueryParameters(BaseQueryParameters):
    """Query parameters for GET /api/v1/tenders (ntis-platform convention + legacy aliases)."""

    status: str | None = None
    portal_slug: str | None = None
    category: str | None = None
    location_state: str | None = None
    location_city: str | None = None
    saved_only: bool | None = None
    msme_exempt: bool | None = None
    max_emd_inr: int | None = Field(default=None, ge=0)
    max_value_inr: int | None = Field(default=None, ge=0)
    deadline_from: date | None = None
    deadline_to: date | None = None
    # Backward-compatible query aliases
    q: str | None = None
    max_emd: int | None = Field(default=None, ge=0)
    max_value: int | None = Field(default=None, ge=0)
    sort: Literal["recent", "closing_soon"] | None = None
    cursor: str | None = None
    limit: int | None = Field(default=None, ge=1, le=200)
    page: int | None = Field(default=None, ge=1)


class TenderListOut(BaseModel):
    items: list[TenderOut]
    # Standardized ntis-platform PagedResult fields
    page_number: int = 1
    page_size: int = 50
    total_count: int | None = None
    total_pages: int | None = None
    has_previous: bool = False
    has_next: bool = False
    # Backward-compatible fields
    next_cursor: str | None = None
    has_more: bool = False
    limit: int
    page: int | None = None
    total: int | None = None


class PortalSummaryOut(BaseModel):
    portal_slug: str
    total: int
    open_count: int


class CategorySummaryOut(BaseModel):
    category: str
    total: int
    open_count: int
    msme_exempt_count: int


class BudgetBracketSummaryOut(BaseModel):
    bracket_key: str
    label: str
    total: int
    msme_exempt_count: int


class TenderSummaryOut(BaseModel):
    """Aggregated reporting metrics across an organization's tenders."""

    total_tenders: int
    open_count: int
    closed_count: int
    amended_count: int
    cancelled_count: int
    closing_within_7_days: int
    msme_exempt_count: int = 0
    latest_crawled_at: datetime | None = None
    by_portal: list[PortalSummaryOut] = Field(default_factory=list)
    by_category: list[CategorySummaryOut] = Field(default_factory=list)
    by_budget_bracket: list[BudgetBracketSummaryOut] = Field(default_factory=list)


class TenderRequirementItemOut(BaseModel):
    category: str
    title: str
    detail: str
    page_number: int
    severity: Literal["mandatory", "advisory", "risk"]


class TenderRequirementsListOut(BaseModel):
    tender_id: UUID
    items: list[TenderRequirementItemOut] = Field(default_factory=list)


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
