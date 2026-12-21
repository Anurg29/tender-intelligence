from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl


class WebsiteLinkCreate(BaseModel):
    """Store a website or document URL in DB for 4-hour background indexing."""

    name: str = Field(min_length=1, max_length=200)
    website_url: HttpUrl
    allowed_domains: list[str] | None = None
    portal_id: UUID | None = None
    tender_id: UUID | None = None
    scraper_config: dict[str, Any] = Field(default_factory=dict)
    sync_interval_hours: int = Field(default=4, ge=1, le=168)


class WebsiteLinkOut(BaseModel):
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
    last_fetched_at: datetime | None = None
    next_fetch_at: datetime
    last_content_hash: str | None = None
    last_status: str
    last_error: str | None = None
    created_at: datetime
    updated_at: datetime


class WebsiteSyncResultOut(BaseModel):
    website_id: UUID
    website_url: str
    status: str  # ok | unchanged | failed
    content_changed: bool
    new_version_id: UUID | None = None
    chunks_indexed: int = 0
    next_fetch_at: datetime
    error: str | None = None
