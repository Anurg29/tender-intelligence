from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AuditLog, IngestionJob
from app.domain.models import IngestionJobRecord
from app.domain.rules import can_transition_job


class IngestionRepositoryProtocol(Protocol):
    def create_or_get_job(
        self,
        *,
        tenant_id: UUID,
        source_id: UUID | None,
        job_type: str,
        idempotency_key: str,
    ) -> tuple[IngestionJobRecord, bool]: ...

    def update_job_status(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        next_status: str,
        counts: dict[str, int] | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> IngestionJobRecord: ...

    def get_job(self, tenant_id: UUID, job_id: UUID) -> IngestionJobRecord | None: ...

    def write_audit_log(
        self,
        *,
        tenant_id: UUID,
        actor_id: str,
        action: str,
        resource_type: str,
        resource_id: UUID | None,
        metadata: dict[str, Any] | None = None,
    ) -> None: ...


def _orm_to_job(job: IngestionJob) -> IngestionJobRecord:
    raw_counts = job.counts_json or {}
    return IngestionJobRecord(
        id=job.id,
        tenant_id=job.tenant_id,
        source_id=job.source_id,
        job_type=job.job_type,
        idempotency_key=job.idempotency_key,
        status=job.status,
        attempts=job.attempts,
        counts_json={str(k): int(v) for k, v in raw_counts.items()},
        error_code=job.error_code,
        error_message=job.error_message,
        started_at=job.started_at,
        finished_at=job.finished_at,
        created_at=job.created_at,
    )


class SqlAlchemyIngestionRepository:
    """SQLAlchemy 2.0 ORM repository for ingestion_jobs and audit_logs."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_or_get_job(
        self,
        *,
        tenant_id: UUID,
        source_id: UUID | None,
        job_type: str,
        idempotency_key: str,
    ) -> tuple[IngestionJobRecord, bool]:
        existing = self._session.scalars(
            select(IngestionJob).where(
                IngestionJob.tenant_id == tenant_id,
                IngestionJob.idempotency_key == idempotency_key,
            )
        ).first()
        if existing:
            return _orm_to_job(existing), False

        job = IngestionJob(
            tenant_id=tenant_id,
            source_id=source_id,
            job_type=job_type,
            idempotency_key=idempotency_key,
            status="queued",
            counts_json={"discovered": 0, "created": 0, "updated": 0, "failed": 0},
        )
        self._session.add(job)
        self._session.flush()
        self._session.refresh(job)
        return _orm_to_job(job), True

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
        job = self._session.scalars(
            select(IngestionJob)
            .where(IngestionJob.tenant_id == tenant_id, IngestionJob.id == job_id)
            .with_for_update()
        ).first()
        if not job:
            raise LookupError(f"Ingestion job {job_id} not found.")
        if not can_transition_job(job.status, next_status):
            raise ValueError(f"Invalid job state transition: {job.status} -> {next_status}")

        now = datetime.now(UTC)
        if next_status == "running":
            job.attempts += 1
            job.started_at = now
        if next_status in ("succeeded", "failed", "permanently_failed"):
            job.finished_at = now
        job.status = next_status
        if counts is not None:
            job.counts_json = dict(counts)
        job.error_code = error_code
        job.error_message = error_message

        self._session.flush()
        self._session.refresh(job)
        return _orm_to_job(job)

    def get_job(self, tenant_id: UUID, job_id: UUID) -> IngestionJobRecord | None:
        job = self._session.scalars(
            select(IngestionJob).where(
                IngestionJob.tenant_id == tenant_id,
                IngestionJob.id == job_id,
            )
        ).first()
        return _orm_to_job(job) if job else None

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
        entry = AuditLog(
            tenant_id=tenant_id,
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            metadata_json=dict(metadata or {}),
        )
        self._session.add(entry)
        self._session.flush()
