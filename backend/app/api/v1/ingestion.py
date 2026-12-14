from urllib.parse import urlparse
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.v1.deps import (
    get_app_settings,
    get_http_client,
    get_ingestion_repo,
    get_tender_repo,
)
from app.connectors.base import SafeHttpClient
from app.core.auth import AuthContext, get_auth_context
from app.core.config import Settings
from app.core.security import _host_matches_allowlist
from app.domain.models import IngestionJobRecord, TenderSourceRecord
from app.ingestion.service import SourceNotFoundError, run_portal_crawl
from app.repositories.ingestion_repo import IngestionRepositoryProtocol
from app.repositories.tender_repo import TenderRepositoryProtocol
from app.schemas.ingestion import IngestionCounts, IngestionRunCreate, IngestionRunOut
from app.schemas.tender import TenderSourceCreate, TenderSourceOut

router = APIRouter(prefix="/ingestion", tags=["ingestion"])


def _to_run_out(job: IngestionJobRecord) -> IngestionRunOut:
    return IngestionRunOut(
        run_id=job.id,
        tenant_id=job.tenant_id,
        source_id=job.source_id,
        job_type=job.job_type,
        idempotency_key=job.idempotency_key,
        status=job.status,
        attempts=job.attempts,
        counts=IngestionCounts(
            discovered=job.counts_json.get("discovered", 0),
            created=job.counts_json.get("created", 0),
            updated=job.counts_json.get("updated", 0),
            failed=job.counts_json.get("failed", 0),
        ),
        error_code=job.error_code,
        error_message=job.error_message,
        started_at=job.started_at,
        finished_at=job.finished_at,
        created_at=job.created_at,
    )


def _to_source_out(source: TenderSourceRecord) -> TenderSourceOut:
    return TenderSourceOut(
        id=source.id,
        tenant_id=source.tenant_id,
        portal_name=source.portal_name,
        portal_key=source.portal_key,
        base_url=source.base_url,
        allowed_domains=source.allowed_domains,
        connector_config=source.connector_config,
        crawl_policy=source.crawl_policy,
        is_active=source.is_active,
        created_at=source.created_at,
        updated_at=source.updated_at,
    )


@router.post("/sources", response_model=TenderSourceOut, status_code=status.HTTP_201_CREATED)
def register_source(
    payload: TenderSourceCreate,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
) -> TenderSourceOut:
    """Register or update a permitted tender portal source."""
    host = (urlparse(str(payload.base_url)).hostname or "").lower()
    if not _host_matches_allowlist(host, payload.allowed_domains):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="base_url host must match allowed_domains.",
        )

    source = tender_repo.create_source(
        tenant_id=auth.tenant_id,
        portal_name=payload.portal_name,
        portal_key=payload.portal_key,
        base_url=str(payload.base_url),
        allowed_domains=payload.allowed_domains,
        connector_config=payload.connector_config,
        crawl_policy=payload.crawl_policy,
    )
    return _to_source_out(source)


@router.get("/sources", response_model=list[TenderSourceOut])
def list_sources(
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
) -> list[TenderSourceOut]:
    """List configured tender sources for the authenticated tenant."""
    return [_to_source_out(s) for s in tender_repo.list_sources(auth.tenant_id)]


@router.post("/runs", response_model=IngestionRunOut, status_code=status.HTTP_200_OK)
def start_ingestion_run(
    payload: IngestionRunCreate,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
    http_client: SafeHttpClient = Depends(get_http_client),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
) -> IngestionRunOut:
    """Trigger a deterministic portal crawl for the specified source."""
    try:
        job = run_portal_crawl(
            tenant_id=auth.tenant_id,
            actor_id=auth.actor_id,
            source_id=payload.source_id,
            idempotency_key=payload.idempotency_key,
            tender_repo=tender_repo,
            ingestion_repo=ingestion_repo,
            http_client=http_client,
            default_max_pages=settings.crawl_max_pages,
            default_max_items=settings.crawl_max_items,
        )
    except SourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return _to_run_out(job)


@router.get("/runs/{run_id}", response_model=IngestionRunOut)
def get_ingestion_run(
    run_id: UUID,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
) -> IngestionRunOut:
    """Read crawl status, counts, failures, and timestamps for an ingestion run."""
    job = ingestion_repo.get_job(auth.tenant_id, run_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ingestion run not found.",
        )
    return _to_run_out(job)
