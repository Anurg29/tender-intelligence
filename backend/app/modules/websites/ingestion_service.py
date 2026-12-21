import logging
from uuid import UUID, uuid4

from app.core.security import SSRFViolationError
from app.domain.models import CrawlJobRecord
from app.modules.categories.repository import CategoryRepositoryProtocol
from app.modules.eligibility.rules import canonicalize_url
from app.modules.tenders.repository import TenderRepositoryProtocol
from app.modules.websites.connectors.base import CrawlFetchError, SafeHttpClient
from app.modules.websites.connectors.registry import get_connector
from app.modules.websites.ingestion_repository import IngestionRepositoryProtocol

logger = logging.getLogger(__name__)


class PortalNotFoundError(LookupError):
    """Raised when a portal does not exist or is inactive for the organization."""


def run_portal_crawl(
    *,
    organization_id: UUID,
    user_id: UUID | None,
    portal_id: UUID,
    idempotency_key: str | None,
    tender_repo: TenderRepositoryProtocol,
    ingestion_repo: IngestionRepositoryProtocol,
    http_client: SafeHttpClient,
    category_repo: CategoryRepositoryProtocol | None = None,
    default_max_pages: int = 5,
    default_max_items: int = 100,
) -> CrawlJobRecord:
    """Execute a bounded, deterministic portal crawl and upsert tenders idempotently."""
    portal = tender_repo.get_portal(organization_id, portal_id)
    if not portal or not portal.is_active:
        raise PortalNotFoundError(f"Active portal {portal_id} not found.")

    idem_key = idempotency_key or f"crawl:{portal.id}:{uuid4()}"
    job, is_new = ingestion_repo.create_or_get_job(
        organization_id=organization_id,
        portal_id=portal.id,
        triggered_by_user_id=user_id,
        job_type="portal_crawl",
        idempotency_key=idem_key,
    )
    if not is_new and job.status in ("succeeded", "running"):
        return job

    job = ingestion_repo.update_job_status(
        organization_id=organization_id,
        job_id=job.id,
        next_status="running",
    )

    stats = {"discovered": 0, "created": 0, "updated": 0, "failed": 0}
    crawl_limits = {
        "max_pages": default_max_pages,
        "max_items": default_max_items,
        **portal.crawl_limits,
    }
    connector = get_connector(portal.slug, portal.scraper_config)
    keyword_map = category_repo.get_keyword_map() if category_repo else None

    try:
        refs = connector.discover(
            listing_url=portal.listing_url,
            allowed_domains=portal.allowed_domains,
            scraper_config=portal.scraper_config,
            crawl_limits=crawl_limits,
            http_client=http_client,
        )
        stats["discovered"] = len(refs)

        for ref in refs:
            try:
                normalized = connector.parse_listing(
                    listing_ref=ref,
                    portal_slug=portal.slug,
                    allowed_domains=portal.allowed_domains,
                    scraper_config=portal.scraper_config,
                    http_client=http_client,
                    category_keywords=keyword_map,
                )
                _, created = tender_repo.upsert_tender(
                    organization_id=organization_id,
                    portal_id=portal.id,
                    created_by_user_id=user_id,
                    portal_slug=normalized.portal_slug,
                    category=normalized.category,
                    location_state=normalized.location_state,
                    location_city=normalized.location_city,
                    estimated_value_inr=normalized.estimated_value_inr,
                    emd_amount_inr=normalized.emd_amount_inr,
                    is_msme_exempt=normalized.is_msme_exempt,
                    title=normalized.title,
                    issuing_authority=normalized.issuing_authority,
                    reference_number=normalized.reference_number,
                    tender_url=canonicalize_url(str(normalized.tender_url)),
                    published_at=normalized.published_at,
                    deadline_at=normalized.deadline_at,
                    status=normalized.status,
                    extra_data=normalized.extra_data,
                )
                if created:
                    stats["created"] += 1
                else:
                    stats["updated"] += 1
            except Exception as item_exc:
                stats["failed"] += 1
                logger.warning(
                    "Failed to parse/upsert listing",
                    extra={"extra_fields": {"url": str(ref.tender_url), "error": str(item_exc)}},
                )

        job = ingestion_repo.update_job_status(
            organization_id=organization_id,
            job_id=job.id,
            next_status="succeeded",
            stats=stats,
        )
        ingestion_repo.log_activity(
            organization_id=organization_id,
            user_id=user_id,
            action="crawl.succeeded",
            entity_type="crawl_job",
            entity_id=job.id,
            portal_id=portal.id,
            details={"portal_slug": portal.slug, "stats": stats},
        )
        return job

    except SSRFViolationError as exc:
        job = ingestion_repo.update_job_status(
            organization_id=organization_id,
            job_id=job.id,
            next_status="failed",
            stats=stats,
            error_code="SSRF_BLOCKED",
            error_message=str(exc),
        )
        ingestion_repo.log_activity(
            organization_id=organization_id,
            user_id=user_id,
            action="crawl.blocked",
            entity_type="crawl_job",
            entity_id=job.id,
            portal_id=portal.id,
            details={"error_code": "SSRF_BLOCKED", "detail": str(exc)},
        )
        return job

    except CrawlFetchError as exc:
        job = ingestion_repo.update_job_status(
            organization_id=organization_id,
            job_id=job.id,
            next_status="failed",
            stats=stats,
            error_code="FETCH_FAILED",
            error_message=str(exc),
        )
        ingestion_repo.log_activity(
            organization_id=organization_id,
            user_id=user_id,
            action="crawl.failed",
            entity_type="crawl_job",
            entity_id=job.id,
            portal_id=portal.id,
            details={"error_code": "FETCH_FAILED", "detail": str(exc)},
        )
        return job

    except Exception as exc:
        logger.exception("Unexpected error during portal crawl")
        job = ingestion_repo.update_job_status(
            organization_id=organization_id,
            job_id=job.id,
            next_status="failed",
            stats=stats,
            error_code="INTERNAL_ERROR",
            error_message=str(exc),
        )
        return job
