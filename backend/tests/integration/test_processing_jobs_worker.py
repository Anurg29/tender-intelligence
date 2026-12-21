import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pymupdf
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.domain.models import ProcessingJobRecord
from app.infrastructure.queue.job_repository import ProgressStage
from app.main import create_app
from app.shared.storage.object_store import LocalDiskObjectStorage, build_pdf_object_key
from app.workers.document_worker import process_one_job_cycle
from tests.conftest import (
    InMemoryAuthRepository,
    InMemoryDocumentRepository,
    InMemoryIngestionRepository,
    InMemoryOrgRepository,
    InMemoryTenderRepository,
)


class InMemoryJobRepository:
    def __init__(self) -> None:
        self.jobs: dict[UUID, ProcessingJobRecord] = {}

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
        for job in self.jobs.values():
            if job.organization_id == organization_id and job.idempotency_key == idempotency_key:
                return job, False
        now = datetime.now(UTC)
        rec = ProcessingJobRecord(
            id=uuid4(),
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
            locked_by=None,
            locked_at=None,
            heartbeat_at=None,
            lease_expires_at=None,
            last_error=None,
            created_at=now,
            updated_at=now,
        )
        self.jobs[rec.id] = rec
        return rec, True

    def get_job(self, organization_id: UUID, job_id: UUID) -> ProcessingJobRecord | None:
        job = self.jobs.get(job_id)
        if job and job.organization_id == organization_id:
            return job
        return None

    def reclaim_expired_jobs(self, *, now: datetime | None = None) -> int:
        ts = now or datetime.now(UTC)
        count = 0
        for job in self.jobs.values():
            if (
                job.job_status == "running"
                and job.lease_expires_at is not None
                and job.lease_expires_at < ts
            ):
                if job.attempt_count >= job.max_attempts:
                    job.job_status = "dead_letter"
                else:
                    job.job_status = "queued"
                    job.next_run_at = ts
                job.locked_by = None
                job.locked_at = None
                job.lease_expires_at = None
                job.updated_at = ts
                count += 1
        return count

    def claim_next_job(
        self,
        *,
        worker_id: str,
        lease_seconds: int = 120,
        job_type: str | None = None,
        now: datetime | None = None,
    ) -> ProcessingJobRecord | None:
        ts = now or datetime.now(UTC)
        for job in self.jobs.values():
            if job.job_status not in ("queued", "failed"):
                continue
            if job.next_run_at > ts:
                continue
            if job_type is not None and job.job_type != job_type:
                continue
            job.job_status = "running"
            job.attempt_count += 1
            job.locked_by = worker_id
            job.locked_at = ts
            job.heartbeat_at = ts
            job.lease_expires_at = ts + timedelta(seconds=lease_seconds)
            job.updated_at = ts
            return job
        return None

    def update_progress(
        self,
        job_id: UUID,
        *,
        progress_stage: ProgressStage,
        progress_percent: int,
        lease_seconds: int = 120,
        now: datetime | None = None,
    ) -> ProcessingJobRecord | None:
        job = self.jobs.get(job_id)
        if job is None:
            return None
        ts = now or datetime.now(UTC)
        job.progress_stage = progress_stage
        job.progress_percent = progress_percent
        job.heartbeat_at = ts
        job.lease_expires_at = ts + timedelta(seconds=lease_seconds)
        job.updated_at = ts
        return job

    def mark_succeeded(
        self,
        job_id: UUID,
        *,
        document_id: UUID | None = None,
        document_version_id: UUID | None = None,
        now: datetime | None = None,
    ) -> ProcessingJobRecord | None:
        job = self.jobs.get(job_id)
        if job is None:
            return None
        ts = now or datetime.now(UTC)
        job.job_status = "succeeded"
        job.progress_stage = "completed"
        job.progress_percent = 100
        job.document_id = document_id
        job.document_version_id = document_version_id
        job.locked_by = None
        job.locked_at = None
        job.lease_expires_at = None
        job.last_error = None
        job.updated_at = ts
        return job

    def mark_failed_or_retry(
        self,
        job_id: UUID,
        *,
        error_message: str,
        backoff_seconds: int = 30,
        now: datetime | None = None,
    ) -> ProcessingJobRecord | None:
        job = self.jobs.get(job_id)
        if job is None:
            return None
        ts = now or datetime.now(UTC)
        job.last_error = error_message
        job.locked_by = None
        job.locked_at = None
        job.lease_expires_at = None
        job.updated_at = ts
        if job.attempt_count >= job.max_attempts:
            job.job_status = "dead_letter"
        else:
            job.job_status = "failed"
            job.next_run_at = ts + timedelta(seconds=backoff_seconds)
        return job


def _make_pdf(tmp_path: Path, text: str) -> tuple[Path, str]:
    pdf_path = tmp_path / "tender.pdf"
    doc = pymupdf.open()  # type: ignore[no-untyped-call]
    doc.new_page().insert_textbox(pymupdf.Rect(72, 72, 500, 400), text)
    doc.save(str(pdf_path))
    doc.close()
    return pdf_path, hashlib.sha256(pdf_path.read_bytes()).hexdigest()


def test_health_readiness_endpoint() -> None:
    app = create_app(Settings(app_env="test", database_url=""))
    with TestClient(app) as client:
        ready = client.get("/api/v1/health/ready")
        assert ready.status_code == 200
        assert ready.json()["status"] == "ready"


def test_worker_idempotency_crash_recovery_and_dead_letter(tmp_path: Path) -> None:
    org_id = uuid4()
    tender_id = uuid4()
    storage = LocalDiskObjectStorage(tmp_path / "storage")
    doc_repo = InMemoryDocumentRepository()
    job_repo = InMemoryJobRepository()

    pdf_path, sha = _make_pdf(tmp_path, "Minimum turnover INR 50 Lakh. EMD INR 40,000.")
    key = build_pdf_object_key(
        organization_id=org_id,
        tender_id=tender_id,
        sha256=sha,
        filename="tender.pdf",
    )
    storage_path = storage.store_file(
        object_key=key,
        file_path=pdf_path,
        content_type="application/pdf",
    )

    # 1. Enqueue is idempotent on (organization_id, idempotency_key)
    job, created = job_repo.enqueue_job(
        organization_id=org_id,
        tender_id=tender_id,
        idempotency_key=f"pdf:{sha}",
        payload={"storage_path": storage_path, "filename": "tender.pdf", "sha256": sha},
        max_attempts=3,
    )
    same_job, created_again = job_repo.enqueue_job(
        organization_id=org_id,
        tender_id=tender_id,
        idempotency_key=f"pdf:{sha}",
        payload={"storage_path": storage_path, "filename": "tender.pdf", "sha256": sha},
    )
    assert created is True and created_again is False and job.id == same_job.id

    # 2. Simulate crashed worker with expired lease -> recovery reclaims & processes cleanly
    job.job_status = "running"
    job.attempt_count = 1
    job.locked_by = "crashed-worker-1"
    job.lease_expires_at = datetime.now(UTC) - timedelta(seconds=10)

    reclaimed, done = process_one_job_cycle(
        worker_id="worker-2",
        job_repo=job_repo,
        doc_repo=doc_repo,
        storage=storage,
        embed_fn=lambda texts: [[0.01] * 768 for _ in texts],
    )
    assert reclaimed == 1
    assert done is not None
    assert done.job_status == "succeeded"
    assert done.progress_stage == "completed"
    assert done.progress_percent == 100
    assert done.document_id is not None

    # 3. Failing job retries up to max_attempts then lands in dead_letter
    bad_job, _ = job_repo.enqueue_job(
        organization_id=org_id,
        tender_id=tender_id,
        idempotency_key="pdf:missing-file",
        payload={
            "storage_path": "local://tender-documents/does-not-exist.pdf",
            "filename": "missing.pdf",
            "sha256": "deadbeef" * 8,
        },
        max_attempts=2,
    )
    _, attempt1 = process_one_job_cycle(
        worker_id="worker-2",
        job_repo=job_repo,
        doc_repo=doc_repo,
        storage=storage,
        embed_fn=lambda texts: [[0.01] * 768 for _ in texts],
        backoff_seconds=0,
    )
    assert attempt1 is not None and attempt1.job_status == "failed"
    assert attempt1.id == bad_job.id

    _, attempt2 = process_one_job_cycle(
        worker_id="worker-2",
        job_repo=job_repo,
        doc_repo=doc_repo,
        storage=storage,
        embed_fn=lambda texts: [[0.01] * 768 for _ in texts],
        backoff_seconds=0,
    )
    assert attempt2 is not None and attempt2.job_status == "dead_letter"


def test_finalize_upload_and_job_status_api(tmp_path: Path) -> None:
    settings = Settings(
        app_env="test",
        database_url="",
        allow_dev_auth_bypass=False,
        supabase_jwt_secret="finalize-api-test-jwt-secret-min-32-chars",
        local_storage_dir=str(tmp_path / "storage"),
    )
    app = create_app(settings)
    auth_repo = InMemoryAuthRepository()
    tender_repo = InMemoryTenderRepository()
    ingestion_repo = InMemoryIngestionRepository()
    job_repo = InMemoryJobRepository()
    app.state.auth_repo = auth_repo
    app.state.org_repo = InMemoryOrgRepository(auth_repo)
    app.state.tender_repo = tender_repo
    app.state.ingestion_repo = ingestion_repo
    app.state.document_repo = InMemoryDocumentRepository()
    app.state.job_repo = job_repo
    app.state.object_storage = LocalDiskObjectStorage(tmp_path / "storage")

    with TestClient(app) as client:
        reg_a = client.post(
            "/api/v1/auth/register",
            json={
                "email": "org-a@example.com",
                "password": "StrongPassword123",
                "full_name": "User A",
                "organization_name": "Org A",
            },
        )
        reg_b = client.post(
            "/api/v1/auth/register",
            json={
                "email": "org-b@example.com",
                "password": "StrongPassword123",
                "full_name": "User B",
                "organization_name": "Org B",
            },
        )
        assert reg_a.status_code == 201 and reg_b.status_code == 201
        headers_a = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}
        headers_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}
        org_a_id = reg_a.json()["user"]["organization_id"]

        tender = client.post(
            "/api/v1/tenders",
            headers=headers_a,
            json={
                "portal_slug": "cppp",
                "title": "Road Resurfacing Tender",
                "tender_url": "https://eprocure.gov.in/tenders/road-resurface-1",
            },
        )
        assert tender.status_code == 200
        tender_id = tender.json()["id"]
        sha = "a" * 64

        signed = client.post(
            "/api/v1/documents/upload-url",
            headers=headers_a,
            json={"tender_id": tender_id, "filename": "nit.pdf", "sha256": sha},
        )
        assert signed.status_code == 200
        object_key = signed.json()["object_key"]
        storage_path = signed.json()["storage_path"]

        # Reject cross-tenant object_key
        bad_key = client.post(
            "/api/v1/documents/finalize",
            headers=headers_a,
            json={
                "tender_id": tender_id,
                "object_key": f"org/{uuid4()}/tender/{tender_id}/{sha}-nit.pdf",
                "storage_path": storage_path,
                "filename": "nit.pdf",
                "sha256": sha,
            },
        )
        assert bad_key.status_code == 403

        # Finalize returns 202 Accepted and is idempotent on repeat
        first = client.post(
            "/api/v1/documents/finalize",
            headers=headers_a,
            json={
                "tender_id": tender_id,
                "object_key": object_key,
                "storage_path": storage_path,
                "filename": "nit.pdf",
                "sha256": sha,
            },
        )
        assert first.status_code == 202
        assert first.json()["deduplicated"] is False
        job_id = first.json()["job"]["id"]
        assert first.json()["job"]["organization_id"] == org_a_id
        assert first.json()["job"]["job_status"] == "queued"
        assert first.json()["job"]["progress_stage"] == "uploaded"

        second = client.post(
            "/api/v1/documents/finalize",
            headers=headers_a,
            json={
                "tender_id": tender_id,
                "object_key": object_key,
                "storage_path": storage_path,
                "filename": "nit.pdf",
                "sha256": sha,
            },
        )
        assert second.status_code == 202
        assert second.json()["deduplicated"] is True
        assert second.json()["job"]["id"] == job_id

        # Status polling works for owner org and returns 404 for another org
        status_a = client.get(f"/api/v1/documents/jobs/{job_id}", headers=headers_a)
        assert status_a.status_code == 200
        assert status_a.json()["id"] == job_id

        status_b = client.get(f"/api/v1/documents/jobs/{job_id}", headers=headers_b)
        assert status_b.status_code == 404
