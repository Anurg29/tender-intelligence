"""Independent async document-processing worker with lease/heartbeat crash recovery.

Run continuously:
    python -m app.workers.document_worker
Run a single cycle (CI/cron/debug):
    python -m app.workers.document_worker --once
"""

import argparse
import logging
import os
import signal
import socket
import time
from collections.abc import Callable
from pathlib import Path
from uuid import UUID

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.domain.models import ProcessingJobRecord
from app.infrastructure.ai.embeddings import EmbedFn, resolve_passage_embedder
from app.infrastructure.queue.job_repository import (
    JobRepositoryProtocol,
    ProgressStage,
    SqlAlchemyJobRepository,
)
from app.modules.documents.indexer import index_pdf_file_batched
from app.modules.documents.repository import (
    DocumentRepositoryProtocol,
    SqlAlchemyDocumentRepository,
)
from app.shared.database.base import (
    create_db_engine,
    create_session_factory,
    set_organization_context,
)
from app.shared.storage.object_store import (
    LocalDiskObjectStorage,
    ObjectStorageProtocol,
    SupabaseObjectStorage,
)

logger = logging.getLogger(__name__)
_STOP_REQUESTED = False

ProgressCallback = Callable[[ProgressStage, int], None]


def _handle_stop(signum: int, _frame: object) -> None:
    global _STOP_REQUESTED
    logger.info("Received signal %s; stopping document worker after current job.", signum)
    _STOP_REQUESTED = True


def default_worker_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}"


def _build_storage(settings: Settings) -> ObjectStorageProtocol:
    if settings.supabase_url and settings.supabase_service_role_key:
        return SupabaseObjectStorage(
            supabase_url=settings.supabase_url,
            service_role_key=settings.supabase_service_role_key,
            bucket=settings.supabase_storage_bucket,
        )
    return LocalDiskObjectStorage(
        root_dir=Path(settings.local_storage_dir),
        bucket=settings.supabase_storage_bucket,
    )


def execute_pdf_index_job(
    job: ProcessingJobRecord,
    *,
    doc_repo: DocumentRepositoryProtocol,
    storage: ObjectStorageProtocol,
    embed_fn: EmbedFn,
    on_progress: ProgressCallback,
    batch_size: int = 64,
    max_pages: int = 1000,
) -> tuple[UUID, UUID | None]:
    """Process one claimed `pdf_index` job with stage progress callbacks."""
    payload = job.payload
    storage_path = str(payload.get("storage_path") or "")
    filename = str(payload.get("filename") or "tender.pdf")
    sha256 = str(payload.get("sha256") or "")
    doc_category = str(payload.get("document_category") or "notice")
    raw_replaces = payload.get("replaces_document_id")
    replaces_id = UUID(str(raw_replaces)) if raw_replaces else None
    if job.tender_id is None:
        raise ValueError("pdf_index job is missing tender_id.")
    if not storage_path or not sha256:
        raise ValueError("pdf_index job payload is missing storage_path or sha256.")

    on_progress("parsing", 15)
    local_path = storage.resolve_local_file(storage_path=storage_path)
    if local_path is None or not local_path.exists():
        raise FileNotFoundError(f"Stored PDF could not be resolved locally: {storage_path}")

    on_progress("chunking", 35)
    on_progress("embedding", 60)
    doc_rec, _pages, _chunks, _dedup = index_pdf_file_batched(
        organization_id=job.organization_id,
        tender_id=job.tender_id,
        user_id=None,
        filename=filename,
        mime_type="application/pdf",
        file_path=local_path,
        sha256=sha256,
        doc_repo=doc_repo,
        storage_backend=storage,
        embed_fn=embed_fn,
        batch_size=batch_size,
        max_pages=max_pages,
        replaces_document_id=replaces_id,
        document_category=doc_category,
    )
    on_progress("indexing", 90)
    return doc_rec.id, doc_rec.current_version_id


def process_one_job_cycle(
    *,
    worker_id: str,
    job_repo: JobRepositoryProtocol,
    doc_repo: DocumentRepositoryProtocol,
    storage: ObjectStorageProtocol,
    embed_fn: EmbedFn,
    lease_seconds: int = 120,
    batch_size: int = 64,
    max_pages: int = 1000,
    backoff_seconds: int = 30,
) -> tuple[int, ProcessingJobRecord | None]:
    """Recover expired leases, claim one due job, execute it, and record final outcome."""
    reclaimed = job_repo.reclaim_expired_jobs()
    claimed = job_repo.claim_next_job(
        worker_id=worker_id,
        lease_seconds=lease_seconds,
        job_type="pdf_index",
    )
    if claimed is None:
        return reclaimed, None

    def _progress(stage: ProgressStage, percent: int) -> None:
        job_repo.update_progress(
            claimed.id,
            progress_stage=stage,
            progress_percent=percent,
            lease_seconds=lease_seconds,
        )

    try:
        doc_id, ver_id = execute_pdf_index_job(
            claimed,
            doc_repo=doc_repo,
            storage=storage,
            embed_fn=embed_fn,
            on_progress=_progress,
            batch_size=batch_size,
            max_pages=max_pages,
        )
        done = job_repo.mark_succeeded(
            claimed.id,
            document_id=doc_id,
            document_version_id=ver_id,
        )
        return reclaimed, done
    except Exception as exc:
        logger.exception(
            "Processing job %s failed on attempt %s", claimed.id, claimed.attempt_count
        )
        failed = job_repo.mark_failed_or_retry(
            claimed.id,
            error_message=str(exc),
            backoff_seconds=backoff_seconds,
        )
        return reclaimed, failed


def run_worker_once(settings: Settings, worker_id: str | None = None) -> tuple[int, str | None]:
    """Execute one reclaim + claim cycle against PostgreSQL."""
    engine = create_db_engine(settings.sqlalchemy_database_url)
    SessionLocal = create_session_factory(engine)
    storage = _build_storage(settings)
    embed_fn = resolve_passage_embedder(settings)
    wid = worker_id or default_worker_id()

    try:
        with SessionLocal() as session:
            with session.begin():
                job_repo = SqlAlchemyJobRepository(session)
                reclaimed = job_repo.reclaim_expired_jobs()
                claimed = job_repo.claim_next_job(
                    worker_id=wid,
                    lease_seconds=settings.worker_lease_seconds,
                    job_type="pdf_index",
                )
        if claimed is None:
            return reclaimed, None

        with SessionLocal() as session:
            with session.begin():
                set_organization_context(session, claimed.organization_id)
                job_repo = SqlAlchemyJobRepository(session)
                doc_repo = SqlAlchemyDocumentRepository(session)

                def _progress(stage: ProgressStage, percent: int) -> None:
                    job_repo.update_progress(
                        claimed.id,
                        progress_stage=stage,
                        progress_percent=percent,
                        lease_seconds=settings.worker_lease_seconds,
                    )

                try:
                    doc_id, ver_id = execute_pdf_index_job(
                        claimed,
                        doc_repo=doc_repo,
                        storage=storage,
                        embed_fn=embed_fn,
                        on_progress=_progress,
                        batch_size=settings.pdf_index_batch_size,
                        max_pages=settings.max_pdf_pages,
                    )
                    done = job_repo.mark_succeeded(
                        claimed.id,
                        document_id=doc_id,
                        document_version_id=ver_id,
                    )
                    return reclaimed, done.job_status if done else "succeeded"
                except Exception as exc:
                    logger.exception("Document worker job %s failed", claimed.id)
                    failed = job_repo.mark_failed_or_retry(
                        claimed.id,
                        error_message=str(exc),
                    )
                    return reclaimed, failed.job_status if failed else "failed"
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Durable async PDF processing worker")
    parser.add_argument("--once", action="store_true", help="Run one job cycle and exit")
    args = parser.parse_args()

    settings = get_settings()
    configure_logging(settings.log_level)
    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)
    wid = default_worker_id()

    if args.once:
        reclaimed, status = run_worker_once(settings, worker_id=wid)
        logger.info("Document worker cycle complete: reclaimed=%s status=%s", reclaimed, status)
        return

    logger.info("Starting document worker %s (poll=%ss)", wid, settings.worker_poll_seconds)
    while not _STOP_REQUESTED:
        reclaimed, status = run_worker_once(settings, worker_id=wid)
        if status is None and not _STOP_REQUESTED:
            time.sleep(settings.worker_poll_seconds)


if __name__ == "__main__":
    main()
