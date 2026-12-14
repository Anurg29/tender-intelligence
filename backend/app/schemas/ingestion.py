from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class IngestionRunCreate(BaseModel):
    """Trigger a portal crawl ingestion run for a configured tender source."""

    source_id: UUID
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=200)


class IngestionCounts(BaseModel):
    discovered: int = 0
    created: int = 0
    updated: int = 0
    failed: int = 0


class IngestionRunOut(BaseModel):
    run_id: UUID
    tenant_id: UUID
    source_id: UUID | None
    job_type: str
    idempotency_key: str
    status: Literal["queued", "running", "succeeded", "failed", "permanently_failed"]
    attempts: int
    counts: IngestionCounts
    error_code: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime | None = None
