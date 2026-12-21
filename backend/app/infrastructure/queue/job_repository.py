from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.models import ProcessingJobRecord
from app.shared.database.base import set_organization_context
from app.shared.database.models import ProcessingJob

JobStatus = Literal["queued", "running", "succeeded", "failed", "dead_letter"]
ProgressStage = Literal[
    "uploaded", "parsing", "chunking", "embedding", "indexing", "completed"
]


class JobRepositoryProtocol(Protocol):
    def enqueue_job(
        self,
        *,
        organization_id: UUID,
        idempotency_key: str,
        job_type: str = "pdf_index",
        tender_id: UUID | None = None,
        document_id: UUID | None = None,
        document_version_id: UUID | None = None,
        payload: dict[str, Any] | None = None,
        max_attempts: int = 3,
    ) -> tuple[ProcessingJobRecord, bool]: ...

    def get_job(self, organization_id: UUID, job_id: UUID) -> ProcessingJobRecord | None: ...

    def reclaim_expired_jobs(self, *, now: datetime | None = None) -> int: ...

    def claim_next_job(
        self,
        *,
        worker_id: str,
        lease_seconds: int = 120,
        job_type: str | None = None,
        now: datetime | None = None,
    ) -> ProcessingJobRecord | None: ...

    def update_progress(
        self,
        job_id: UUID,
        *,
        progress_stage: ProgressStage,
        progress_percent: int,
        lease_seconds: int = 120,
        now: datetime | None = None,
    ) -> ProcessingJobRecord | None: ...

    def mark_succeeded(
        self,
        job_id: UUID,
        *,
        document_id: UUID | None = None,
        document_version_id: UUID | None = None,
        now: datetime | None = None,
    ) -> ProcessingJobRecord | None: ...

    def mark_failed_or_retry(
        self,
        job_id: UUID,
        *,
        error_message: str,
        backoff_seconds: int = 30,
        now: datetime | None = None,
    ) -> ProcessingJobRecord | None: ...


def _orm_to_job(row: ProcessingJob) -> ProcessingJobRecord:
    return ProcessingJobRecord(
        id=row.id,
        organization_id=row.organization_id,
        tender_id=row.tender_id,
        document_id=row.document_id,
        document_version_id=row.document_version_id,
        job_type=row.job_type,
        idempotency_key=row.idempotency_key,
        job_status=row.job_status,
        progress_stage=row.progress_stage,
        progress_percent=int(row.progress_percent),
        payload=dict(row.payload or {}),
        attempt_count=int(row.attempt_count),
        max_attempts=int(row.max_attempts),
        next_run_at=row.next_run_at,
        locked_by=row.locked_by,
        locked_at=row.locked_at,
        heartbeat_at=row.heartbeat_at,
        lease_expires_at=row.lease_expires_at,
        last_error=row.last_error,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class SqlAlchemyJobRepository:
    """PostgreSQL durable job queue repository using FOR UPDATE SKIP LOCKED + leases."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def enqueue_job(
        self,
        *,
        organization_id: UUID,
        idempotency_key: str,
        job_type: str = "pdf_index",
        tender_id: UUID | None = None,
        document_id: UUID | None = None,
        document_version_id: UUID | None = None,
        payload: dict[str, Any] | None = None,
        max_attempts: int = 3,
    ) -> tuple[ProcessingJobRecord, bool]:
        set_organization_context(self._session, organization_id)
        existing = self._session.scalars(
            select(ProcessingJob).where(
                ProcessingJob.organization_id == organization_id,
                ProcessingJob.idempotency_key == idempotency_key,
            )
        ).first()
        if existing is not None:
            return _orm_to_job(existing), False

        now = datetime.now(UTC)
        row = ProcessingJob(
            organization_id=organization_id,
            tender_id=tender_id,
            document_id=document_id,
            document_version_id=document_version_id,
            job_type=job_type,
            idempotency_key=idempotency_key,
            job_status="queued",
            progress_stage="uploaded",
            progress_percent=0,
            payload=dict(payload or {}),
            attempt_count=0,
            max_attempts=max_attempts,
            next_run_at=now,
        )
        self._session.add(row)
        self._session.flush()
        self._session.refresh(row)
        return _orm_to_job(row), True

    def get_job(self, organization_id: UUID, job_id: UUID) -> ProcessingJobRecord | None:
        row = self._session.scalars(
            select(ProcessingJob).where(
                ProcessingJob.organization_id == organization_id,
                ProcessingJob.id == job_id,
            )
        ).first()
        return _orm_to_job(row) if row is not None else None

    def reclaim_expired_jobs(self, *, now: datetime | None = None) -> int:
        ts = now or datetime.now(UTC)
        expired = list(
            self._session.scalars(
                select(ProcessingJob)
                .where(
                    ProcessingJob.job_status == "running",
                    ProcessingJob.lease_expires_at.is_not(None),
                    ProcessingJob.lease_expires_at < ts,
                )
                .with_for_update(skip_locked=True)
            ).all()
        )
        for row in expired:
            if row.attempt_count >= row.max_attempts:
                row.job_status = "dead_letter"
                row.last_error = row.last_error or "Worker lease expired after max attempts."
            else:
                row.job_status = "queued"
                row.next_run_at = ts
                row.last_error = row.last_error or "Worker lease expired; job reclaimed."
            row.locked_by = None
            row.locked_at = None
            row.lease_expires_at = None
            row.updated_at = ts
        if expired:
            self._session.flush()
        return len(expired)

    def claim_next_job(
        self,
        *,
        worker_id: str,
        lease_seconds: int = 120,
        job_type: str | None = None,
        now: datetime | None = None,
    ) -> ProcessingJobRecord | None:
        ts = now or datetime.now(UTC)
        stmt = (
            select(ProcessingJob)
            .where(
                ProcessingJob.job_status.in_(["queued", "failed"]),
                ProcessingJob.next_run_at <= ts,
            )
            .order_by(ProcessingJob.next_run_at.asc(), ProcessingJob.created_at.asc())
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if job_type is not None:
            stmt = stmt.where(ProcessingJob.job_type == job_type)

        row = self._session.scalars(stmt).first()
        if row is None:
            return None

        row.job_status = "running"
        row.attempt_count += 1
        row.locked_by = worker_id
        row.locked_at = ts
        row.heartbeat_at = ts
        row.lease_expires_at = ts + timedelta(seconds=lease_seconds)
        row.updated_at = ts
        self._session.flush()
        self._session.refresh(row)
        return _orm_to_job(row)

    def update_progress(
        self,
        job_id: UUID,
        *,
        progress_stage: ProgressStage,
        progress_percent: int,
        lease_seconds: int = 120,
        now: datetime | None = None,
    ) -> ProcessingJobRecord | None:
        row = self._session.get(ProcessingJob, job_id)
        if row is None:
            return None
        ts = now or datetime.now(UTC)
        row.progress_stage = progress_stage
        row.progress_percent = max(0, min(100, int(progress_percent)))
        row.heartbeat_at = ts
        row.lease_expires_at = ts + timedelta(seconds=lease_seconds)
        row.updated_at = ts
        self._session.flush()
        self._session.refresh(row)
        return _orm_to_job(row)

    def mark_succeeded(
        self,
        job_id: UUID,
        *,
        document_id: UUID | None = None,
        document_version_id: UUID | None = None,
        now: datetime | None = None,
    ) -> ProcessingJobRecord | None:
        row = self._session.get(ProcessingJob, job_id)
        if row is None:
            return None
        ts = now or datetime.now(UTC)
        row.job_status = "succeeded"
        row.progress_stage = "completed"
        row.progress_percent = 100
        if document_id is not None:
            row.document_id = document_id
        if document_version_id is not None:
            row.document_version_id = document_version_id
        row.locked_by = None
        row.locked_at = None
        row.heartbeat_at = ts
        row.lease_expires_at = None
        row.last_error = None
        row.updated_at = ts
        self._session.flush()
        self._session.refresh(row)
        return _orm_to_job(row)

    def mark_failed_or_retry(
        self,
        job_id: UUID,
        *,
        error_message: str,
        backoff_seconds: int = 30,
        now: datetime | None = None,
    ) -> ProcessingJobRecord | None:
        row = self._session.get(ProcessingJob, job_id)
        if row is None:
            return None
        ts = now or datetime.now(UTC)
        row.last_error = error_message[:1000]
        row.locked_by = None
        row.locked_at = None
        row.lease_expires_at = None
        row.updated_at = ts
        if row.attempt_count >= row.max_attempts:
            row.job_status = "dead_letter"
        else:
            delay = backoff_seconds * (2 ** max(0, row.attempt_count - 1))
            row.job_status = "failed"
            row.next_run_at = ts + timedelta(seconds=delay)
        self._session.flush()
        self._session.refresh(row)
        return _orm_to_job(row)
