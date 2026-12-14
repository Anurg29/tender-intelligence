from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.connectors.base import SafeHttpClient
from app.core.config import Settings
from app.domain.models import IngestionJobRecord, TenderRecord, TenderSourceRecord
from app.domain.rules import (
    can_transition_job,
    decode_tender_cursor,
    encode_tender_cursor,
)
from app.main import create_app
from app.schemas.tender import PortalSummaryOut, TenderSummaryOut

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


class InMemoryTenderRepository:
    """In-memory test double enforcing the exact uniqueness, join, and keyset rules."""

    def __init__(self) -> None:
        self.sources: dict[UUID, TenderSourceRecord] = {}
        self.tenders: dict[UUID, TenderRecord] = {}

    def create_source(
        self,
        *,
        tenant_id: UUID,
        portal_name: str,
        portal_key: str,
        base_url: str,
        allowed_domains: list[str],
        connector_config: dict[str, Any],
        crawl_policy: dict[str, Any],
    ) -> TenderSourceRecord:
        now = datetime.now(UTC)
        for src in self.sources.values():
            if src.tenant_id == tenant_id and src.portal_key == portal_key:
                src.portal_name = portal_name
                src.base_url = base_url
                src.allowed_domains = list(allowed_domains)
                src.connector_config = dict(connector_config)
                src.crawl_policy = dict(crawl_policy)
                src.updated_at = now
                return src

        src = TenderSourceRecord(
            id=uuid4(),
            tenant_id=tenant_id,
            portal_name=portal_name,
            portal_key=portal_key,
            base_url=base_url,
            connector_config=dict(connector_config),
            allowed_domains=list(allowed_domains),
            crawl_policy=dict(crawl_policy),
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        self.sources[src.id] = src
        return src

    def get_source(self, tenant_id: UUID, source_id: UUID) -> TenderSourceRecord | None:
        src = self.sources.get(source_id)
        if src and src.tenant_id == tenant_id:
            return src
        return None

    def list_sources(self, tenant_id: UUID) -> list[TenderSourceRecord]:
        return [s for s in self.sources.values() if s.tenant_id == tenant_id]

    def upsert_tender(
        self,
        *,
        tenant_id: UUID,
        source_id: UUID | None,
        portal_id: str,
        title: str,
        authority: str | None,
        tender_reference: str,
        notice_url: str,
        publish_date: datetime | None,
        deadline: datetime | None,
        status: str,
        raw_metadata: dict[str, Any],
    ) -> tuple[TenderRecord, bool]:
        now = datetime.now(UTC)
        for existing in self.tenders.values():
            if existing.tenant_id != tenant_id:
                continue
            same_ref = (
                existing.portal_id == portal_id
                and existing.tender_reference == tender_reference
            )
            same_url = existing.notice_url == notice_url
            if same_ref or same_url:
                existing.source_id = source_id or existing.source_id
                existing.title = title
                existing.authority = authority or existing.authority
                existing.tender_reference = tender_reference
                existing.notice_url = notice_url
                existing.publish_date = publish_date or existing.publish_date
                existing.deadline = deadline or existing.deadline
                existing.status = status
                existing.raw_metadata = dict(raw_metadata)
                existing.last_crawled_at = now
                existing.updated_at = now
                return existing, False

        rec = TenderRecord(
            id=uuid4(),
            tenant_id=tenant_id,
            source_id=source_id,
            portal_id=portal_id,
            title=title,
            authority=authority,
            tender_reference=tender_reference,
            notice_url=notice_url,
            publish_date=publish_date,
            deadline=deadline,
            status=status,
            raw_metadata=dict(raw_metadata),
            first_seen_at=now,
            last_crawled_at=now,
            created_at=now,
            updated_at=now,
        )
        self.tenders[rec.id] = rec
        return rec, True

    def get_tender_with_source(
        self, tenant_id: UUID, tender_id: UUID
    ) -> tuple[TenderRecord, TenderSourceRecord | None] | None:
        rec = self.tenders.get(tender_id)
        if not rec or rec.tenant_id != tenant_id:
            return None
        src = self.sources.get(rec.source_id) if rec.source_id else None
        return rec, src

    def list_tenders_paginated(
        self,
        tenant_id: UUID,
        *,
        status: str | None = None,
        portal_id: str | None = None,
        cursor: str | None = None,
        limit: int = 50,
    ) -> tuple[list[TenderRecord], str | None, bool]:
        rows = [
            t
            for t in self.tenders.values()
            if t.tenant_id == tenant_id
            and (status is None or t.status == status)
            and (portal_id is None or t.portal_id == portal_id)
        ]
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


class InMemoryReportingRepository:
    """In-memory reporting repository mirroring optimized SQL CTE summary."""

    def __init__(self, tender_repo: InMemoryTenderRepository) -> None:
        self._tender_repo = tender_repo

    def get_tender_summary(self, tenant_id: UUID) -> TenderSummaryOut:
        rows = [t for t in self._tender_repo.tenders.values() if t.tenant_id == tenant_id]
        now = datetime.now(UTC)
        horizon = now + timedelta(days=7)
        by_portal_map: dict[str, list[TenderRecord]] = {}
        for row in rows:
            by_portal_map.setdefault(row.portal_id, []).append(row)

        by_portal = [
            PortalSummaryOut(
                portal_id=pid,
                total=len(items),
                open_count=sum(1 for i in items if i.status == "open"),
            )
            for pid, items in sorted(by_portal_map.items(), key=lambda kv: (-len(kv[1]), kv[0]))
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
                if r.status == "open" and r.deadline is not None and now <= r.deadline <= horizon
            ),
            latest_crawled_at=max((r.last_crawled_at for r in rows), default=None),
            by_portal=by_portal,
        )


class InMemoryIngestionRepository:
    """In-memory test double for ingestion_jobs and audit_logs."""

    def __init__(self) -> None:
        self.jobs: dict[UUID, IngestionJobRecord] = {}
        self.audit_logs: list[dict[str, Any]] = []

    def create_or_get_job(
        self,
        *,
        tenant_id: UUID,
        source_id: UUID | None,
        job_type: str,
        idempotency_key: str,
    ) -> tuple[IngestionJobRecord, bool]:
        for job in self.jobs.values():
            if job.tenant_id == tenant_id and job.idempotency_key == idempotency_key:
                return job, False

        job = IngestionJobRecord(
            id=uuid4(),
            tenant_id=tenant_id,
            source_id=source_id,
            job_type=job_type,
            idempotency_key=idempotency_key,
            status="queued",
            attempts=0,
            counts_json={"discovered": 0, "created": 0, "updated": 0, "failed": 0},
            created_at=datetime.now(UTC),
        )
        self.jobs[job.id] = job
        return job, True

    def update_job_status(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        next_status: str,
        counts: dict[str, int] | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> IngestionJobRecord:
        job = self.jobs.get(job_id)
        if not job or job.tenant_id != tenant_id:
            raise LookupError(f"Job {job_id} not found.")
        if not can_transition_job(job.status, next_status):
            raise ValueError(f"Invalid transition {job.status} -> {next_status}")
        now = datetime.now(UTC)
        job.status = next_status
        if next_status == "running":
            job.attempts += 1
            job.started_at = now
        if next_status in ("succeeded", "failed", "permanently_failed"):
            job.finished_at = now
        if counts is not None:
            job.counts_json = dict(counts)
        job.error_code = error_code
        job.error_message = error_message
        return job

    def get_job(self, tenant_id: UUID, job_id: UUID) -> IngestionJobRecord | None:
        job = self.jobs.get(job_id)
        if job and job.tenant_id == tenant_id:
            return job
        return None

    def write_audit_log(
        self,
        *,
        tenant_id: UUID,
        actor_id: str,
        action: str,
        resource_type: str,
        resource_id: UUID | None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.audit_logs.append(
            {
                "tenant_id": tenant_id,
                "actor_id": actor_id,
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "metadata": metadata or {},
            }
        )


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
def test_client() -> Iterator[TestClient]:
    settings = Settings(app_env="test", database_url="", allow_dev_auth_bypass=True)
    app = create_app(settings)
    tender_repo = InMemoryTenderRepository()
    app.state.tender_repo = tender_repo
    app.state.reporting_repo = InMemoryReportingRepository(tender_repo)
    app.state.ingestion_repo = InMemoryIngestionRepository()
    app.state.http_client = SafeHttpClient(resolver=public_dns_resolver)
    with TestClient(app) as client:
        yield client
