from urllib.parse import urlparse
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.v1.deps import (
    get_app_settings,
    get_http_client,
    get_ingestion_repo,
    get_optional_category_repo,
    get_tender_repo,
)
from app.core.auth import AuthContext, get_auth_context
from app.core.config import Settings
from app.core.security import _host_matches_allowlist
from app.domain.models import CrawlJobRecord, PortalRecord
from app.modules.categories.repository import CategoryRepositoryProtocol
from app.modules.tenders.repository import TenderRepositoryProtocol
from app.modules.tenders.schemas import PortalCreate, PortalOut
from app.modules.websites.connectors.base import SafeHttpClient
from app.modules.websites.ingestion_repository import IngestionRepositoryProtocol
from app.modules.websites.ingestion_schemas import CrawlRunCreate, CrawlRunOut, CrawlStats
from app.modules.websites.ingestion_service import PortalNotFoundError, run_portal_crawl

router = APIRouter(prefix="/ingestion", tags=["ingestion"])


def _to_run_out(job: CrawlJobRecord) -> CrawlRunOut:
    return CrawlRunOut(
        run_id=job.id,
        organization_id=job.organization_id,
        portal_id=job.portal_id,
        triggered_by_user_id=job.triggered_by_user_id,
        job_type=job.job_type,
        idempotency_key=job.idempotency_key,
        status=job.status,
        retry_count=job.retry_count,
        stats=CrawlStats(
            discovered=job.stats.get("discovered", 0),
            created=job.stats.get("created", 0),
            updated=job.stats.get("updated", 0),
            failed=job.stats.get("failed", 0),
        ),
        error_code=job.error_code,
        error_message=job.error_message,
        started_at=job.started_at,
        finished_at=job.finished_at,
        created_at=job.created_at,
    )


def _to_portal_out(portal: PortalRecord) -> PortalOut:
    return PortalOut(
        id=portal.id,
        organization_id=portal.organization_id,
        created_by_user_id=portal.created_by_user_id,
        name=portal.name,
        slug=portal.slug,
        listing_url=portal.listing_url,
        allowed_domains=portal.allowed_domains,
        scraper_config=portal.scraper_config,
        crawl_limits=portal.crawl_limits,
        is_active=portal.is_active,
        created_at=portal.created_at,
        updated_at=portal.updated_at,
    )


@router.post("/portals", response_model=PortalOut, status_code=status.HTTP_201_CREATED)
def register_portal(
    payload: PortalCreate,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
) -> PortalOut:
    """Register or update a permitted tender portal."""
    host = (urlparse(str(payload.listing_url)).hostname or "").lower()
    if not _host_matches_allowlist(host, payload.allowed_domains):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="listing_url host must match allowed_domains.",
        )

    portal = tender_repo.create_portal(
        organization_id=auth.organization_id,
        created_by_user_id=auth.user_id,
        name=payload.name,
        slug=payload.slug,
        listing_url=str(payload.listing_url),
        allowed_domains=payload.allowed_domains,
        scraper_config=payload.scraper_config,
        crawl_limits=payload.crawl_limits,
    )
    return _to_portal_out(portal)


@router.get("/portals", response_model=list[PortalOut])
def list_portals(
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
) -> list[PortalOut]:
    """List configured portals for the authenticated organization."""
    return [_to_portal_out(p) for p in tender_repo.list_portals(auth.organization_id)]


@router.post("/runs", response_model=CrawlRunOut, status_code=status.HTTP_200_OK)
def start_crawl_run(
    payload: CrawlRunCreate,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
    category_repo: CategoryRepositoryProtocol | None = Depends(  # noqa: B008
        get_optional_category_repo
    ),
    http_client: SafeHttpClient = Depends(get_http_client),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
) -> CrawlRunOut:
    """Trigger a deterministic portal crawl for the specified portal."""
    try:
        job = run_portal_crawl(
            organization_id=auth.organization_id,
            user_id=auth.user_id,
            portal_id=payload.portal_id,
            idempotency_key=payload.idempotency_key,
            tender_repo=tender_repo,
            ingestion_repo=ingestion_repo,
            http_client=http_client,
            category_repo=category_repo,
            default_max_pages=settings.crawl_max_pages,
            default_max_items=settings.crawl_max_items,
        )
    except PortalNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return _to_run_out(job)


@router.get("/runs/{run_id}", response_model=CrawlRunOut)
def get_crawl_run(
    run_id: UUID,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
) -> CrawlRunOut:
    """Read crawl status, stats, failures, and timestamps for a crawl run."""
    job = ingestion_repo.get_job(auth.organization_id, run_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Crawl run not found.",
        )
    return _to_run_out(job)
