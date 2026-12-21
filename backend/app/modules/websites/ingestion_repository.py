from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.models import CrawlJobRecord
from app.modules.eligibility.rules import can_transition_job
from app.shared.database.models import ActivityLog, CrawlJob


class IngestionRepositoryProtocol(Protocol):
    def create_or_get_job(
        self,
        *,
        organization_id: UUID,
        portal_id: UUID | None,
        triggered_by_user_id: UUID | None,
        job_type: str,
        idempotency_key: str,
    ) -> tuple[CrawlJobRecord, bool]: ...

    def update_job_status(
        self,
        *,
        organization_id: UUID,
        job_id: UUID,
        next_status: str,
        stats: dict[str, int] | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> CrawlJobRecord: ...

    def get_job(self, organization_id: UUID, job_id: UUID) -> CrawlJobRecord | None: ...

    def log_activity(
        self,
        *,
        organization_id: UUID,
        user_id: UUID | None,
        action: str,
        entity_type: str,
        entity_id: UUID | None,
        tender_id: UUID | None = None,
        portal_id: UUID | None = None,
        details: dict[str, Any] | None = None,
    ) -> None: ...


def _orm_to_job(job: CrawlJob) -> CrawlJobRecord:
    raw_stats = job.stats or {}
    return CrawlJobRecord(
        id=job.id,
        organization_id=job.organization_id,
        portal_id=job.portal_id,
        triggered_by_user_id=job.triggered_by_user_id,
        job_type=job.job_type,
        idempotency_key=job.idempotency_key,
        status=job.status,
        retry_count=job.retry_count,
        stats={str(k): int(v) for k, v in raw_stats.items()},
        error_code=job.error_code,
        error_message=job.error_message,
        started_at=job.started_at,
        finished_at=job.finished_at,
        created_at=job.created_at,
    )


class SqlAlchemyIngestionRepository:
    """SQLAlchemy 2.0 ORM repository for crawl_jobs and activity_logs."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_or_get_job(
        self,
        *,
        organization_id: UUID,
        portal_id: UUID | None,
        triggered_by_user_id: UUID | None,
        job_type: str,
        idempotency_key: str,
    ) -> tuple[CrawlJobRecord, bool]:
        existing = self._session.scalars(
            select(CrawlJob).where(
                CrawlJob.organization_id == organization_id,
                CrawlJob.idempotency_key == idempotency_key,
            )
        ).first()
        if existing:
            return _orm_to_job(existing), False

        job = CrawlJob(
            organization_id=organization_id,
            portal_id=portal_id,
            triggered_by_user_id=triggered_by_user_id,
            job_type=job_type,
            idempotency_key=idempotency_key,
            status="queued",
            stats={"discovered": 0, "created": 0, "updated": 0, "failed": 0},
        )
        self._session.add(job)
        self._session.flush()
        self._session.refresh(job)
        return _orm_to_job(job), True

    def update_job_status(
        self,
        *,
        organization_id: UUID,
        job_id: UUID,
        next_status: str,
        stats: dict[str, int] | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> CrawlJobRecord:
        job = self._session.scalars(
            select(CrawlJob)
            .where(CrawlJob.organization_id == organization_id, CrawlJob.id == job_id)
            .with_for_update()
        ).first()
        if not job:
            raise LookupError(f"Crawl job {job_id} not found.")
        if not can_transition_job(job.status, next_status):
            raise ValueError(f"Invalid job state transition: {job.status} -> {next_status}")

        now = datetime.now(UTC)
        if next_status == "running":
            job.retry_count += 1
            job.started_at = now
        if next_status in ("succeeded", "failed", "permanently_failed"):
            job.finished_at = now
        job.status = next_status
        if stats is not None:
            job.stats = dict(stats)
        job.error_code = error_code
        job.error_message = error_message

        self._session.flush()
        self._session.refresh(job)
        return _orm_to_job(job)

    def get_job(self, organization_id: UUID, job_id: UUID) -> CrawlJobRecord | None:
        job = self._session.scalars(
            select(CrawlJob).where(
                CrawlJob.organization_id == organization_id,
                CrawlJob.id == job_id,
            )
        ).first()
        return _orm_to_job(job) if job else None

    def log_activity(
        self,
        *,
        organization_id: UUID,
        user_id: UUID | None,
        action: str,
        entity_type: str,
        entity_id: UUID | None,
        tender_id: UUID | None = None,
        portal_id: UUID | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        entry = ActivityLog(
            organization_id=organization_id,
            user_id=user_id,
            tender_id=tender_id,
            portal_id=portal_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=dict(details or {}),
        )
        self._session.add(entry)
        self._session.flush()
