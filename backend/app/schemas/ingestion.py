from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class CrawlRunCreate(BaseModel):
    """Trigger a portal crawl run for a configured portal."""

    portal_id: UUID
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=200)


class CrawlStats(BaseModel):
    discovered: int = 0
    created: int = 0
    updated: int = 0
    failed: int = 0


class CrawlRunOut(BaseModel):
    run_id: UUID
    organization_id: UUID
    portal_id: UUID | None
    triggered_by_user_id: UUID | None
    job_type: str
    idempotency_key: str
    status: Literal["queued", "running", "succeeded", "failed", "permanently_failed"]
    retry_count: int
    stats: CrawlStats
    error_code: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime | None = None
