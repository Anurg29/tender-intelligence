import logging
from uuid import UUID, uuid4

from app.connectors.base import CrawlFetchError, SafeHttpClient
from app.connectors.registry import get_connector
from app.core.security import SSRFViolationError
from app.domain.models import IngestionJobRecord
from app.domain.rules import canonicalize_url
from app.repositories.ingestion_repo import IngestionRepositoryProtocol
from app.repositories.tender_repo import TenderRepositoryProtocol

logger = logging.getLogger(__name__)


class SourceNotFoundError(LookupError):
    """Raised when a tender source does not exist or is inactive for the tenant."""


def run_portal_crawl(
    *,
    tenant_id: UUID,
    actor_id: str,
    source_id: UUID,
    idempotency_key: str | None,
    tender_repo: TenderRepositoryProtocol,
    ingestion_repo: IngestionRepositoryProtocol,
    http_client: SafeHttpClient,
    default_max_pages: int = 5,
    default_max_items: int = 100,
) -> IngestionJobRecord:
    """Execute a bounded, deterministic portal crawl and upsert tenders idempotently."""
    source = tender_repo.get_source(tenant_id, source_id)
    if not source or not source.is_active:
        raise SourceNotFoundError(f"Active tender source {source_id} not found.")

    idem_key = idempotency_key or f"crawl:{source.id}:{uuid4()}"
    job, is_new = ingestion_repo.create_or_get_job(
        tenant_id=tenant_id,
        source_id=source.id,
        job_type="portal_crawl",
        idempotency_key=idem_key,
    )
    if not is_new and job.status in ("succeeded", "running"):
        return job

    job = ingestion_repo.update_job_status(
        tenant_id=tenant_id,
        job_id=job.id,
        next_status="running",
    )

    counts = {"discovered": 0, "created": 0, "updated": 0, "failed": 0}
    crawl_policy = {
        "max_pages": default_max_pages,
        "max_items": default_max_items,
        **source.crawl_policy,
    }
    connector = get_connector(source.portal_key, source.connector_config)

    try:
        refs = connector.discover(
            base_url=source.base_url,
            allowed_domains=source.allowed_domains,
            connector_config=source.connector_config,
            crawl_policy=crawl_policy,
            http_client=http_client,
        )
        counts["discovered"] = len(refs)

        for ref in refs:
            try:
                normalized = connector.parse_listing(
                    listing_ref=ref,
                    portal_id=source.portal_key,
                    allowed_domains=source.allowed_domains,
                    connector_config=source.connector_config,
                    http_client=http_client,
                )
                _, created = tender_repo.upsert_tender(
                    tenant_id=tenant_id,
                    source_id=source.id,
                    portal_id=normalized.portal_id,
                    title=normalized.title,
                    authority=normalized.authority,
                    tender_reference=normalized.tender_reference,
                    notice_url=canonicalize_url(str(normalized.notice_url)),
                    publish_date=normalized.publish_date,
                    deadline=normalized.deadline,
                    status=normalized.status,
                    raw_metadata=normalized.raw_metadata,
                )
                if created:
                    counts["created"] += 1
                else:
                    counts["updated"] += 1
            except Exception as item_exc:
                counts["failed"] += 1
                logger.warning(
                    "Failed to parse/upsert listing",
                    extra={"extra_fields": {"url": str(ref.notice_url), "error": str(item_exc)}},
                )

        job = ingestion_repo.update_job_status(
            tenant_id=tenant_id,
            job_id=job.id,
            next_status="succeeded",
            counts=counts,
        )
        ingestion_repo.write_audit_log(
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="ingestion.run.succeeded",
            resource_type="ingestion_job",
            resource_id=job.id,
            metadata={"source_id": str(source.id), "counts": counts},
        )
        return job

    except SSRFViolationError as exc:
        job = ingestion_repo.update_job_status(
            tenant_id=tenant_id,
            job_id=job.id,
            next_status="failed",
            counts=counts,
            error_code="SSRF_BLOCKED",
            error_message=str(exc),
        )
        ingestion_repo.write_audit_log(
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="ingestion.run.blocked",
            resource_type="ingestion_job",
            resource_id=job.id,
            metadata={"error_code": "SSRF_BLOCKED", "detail": str(exc)},
        )
        return job

    except CrawlFetchError as exc:
        job = ingestion_repo.update_job_status(
            tenant_id=tenant_id,
            job_id=job.id,
            next_status="failed",
            counts=counts,
            error_code="FETCH_FAILED",
            error_message=str(exc),
        )
        ingestion_repo.write_audit_log(
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="ingestion.run.failed",
            resource_type="ingestion_job",
            resource_id=job.id,
            metadata={"error_code": "FETCH_FAILED", "detail": str(exc)},
        )
        return job

    except Exception as exc:
        logger.exception("Unexpected error during portal crawl")
        job = ingestion_repo.update_job_status(
            tenant_id=tenant_id,
            job_id=job.id,
            next_status="failed",
            counts=counts,
            error_code="INTERNAL_ERROR",
            error_message=str(exc),
        )
        return job
