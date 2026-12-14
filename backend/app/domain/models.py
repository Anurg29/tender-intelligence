from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass(slots=True)
class TenderSourceRecord:
    id: UUID
    tenant_id: UUID
    portal_name: str
    portal_key: str
    base_url: str
    connector_config: dict[str, Any]
    allowed_domains: list[str]
    crawl_policy: dict[str, Any]
    is_active: bool
    created_at: datetime
    updated_at: datetime


@dataclass(slots=True)
class TenderRecord:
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


@dataclass(slots=True)
class IngestionJobRecord:
    id: UUID
    tenant_id: UUID
    source_id: UUID | None
    job_type: str
    idempotency_key: str
    status: str
    attempts: int
    counts_json: dict[str, int] = field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime | None = None
