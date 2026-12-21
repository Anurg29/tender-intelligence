from urllib.parse import urlparse
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.v1.deps import (
    get_app_settings,
    get_embed_fn,
    get_http_client,
    get_ingestion_repo,
    get_optional_category_repo,
    get_tender_repo,
    get_website_repo,
)
from app.core.auth import AuthContext, get_auth_context
from app.core.config import Settings
from app.core.security import _host_matches_allowlist
from app.domain.models import WebsiteLinkRecord
from app.infrastructure.ai.embeddings import EmbedFn
from app.modules.categories.repository import CategoryRepositoryProtocol
from app.modules.eligibility.rules import canonicalize_url
from app.modules.tenders.repository import TenderRepositoryProtocol
from app.modules.websites.connectors.base import SafeHttpClient
from app.modules.websites.ingestion_repository import IngestionRepositoryProtocol
from app.modules.websites.repository import WebsiteRepositoryProtocol
from app.modules.websites.schemas import WebsiteLinkCreate, WebsiteLinkOut, WebsiteSyncResultOut
from app.modules.websites.sync_service import sync_single_website

router = APIRouter(prefix="/websites", tags=["websites"])


def _to_website_out(rec: WebsiteLinkRecord) -> WebsiteLinkOut:
    return WebsiteLinkOut(
        id=rec.id,
        organization_id=rec.organization_id,
        portal_id=rec.portal_id,
        tender_id=rec.tender_id,
        created_by_user_id=rec.created_by_user_id,
        name=rec.name,
        website_url=rec.website_url,
        allowed_domains=rec.allowed_domains,
        scraper_config=rec.scraper_config,
        sync_interval_hours=rec.sync_interval_hours,
        is_active=rec.is_active,
        last_fetched_at=rec.last_fetched_at,
        next_fetch_at=rec.next_fetch_at,
        last_content_hash=rec.last_content_hash,
        last_status=rec.last_status,
        last_error=rec.last_error,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


@router.post("", response_model=WebsiteLinkOut, status_code=status.HTTP_201_CREATED)
def store_website_link(
    payload: WebsiteLinkCreate,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    website_repo: WebsiteRepositoryProtocol = Depends(get_website_repo),  # noqa: B008
) -> WebsiteLinkOut:
    """Store a website/document URL in the DB for 4-hour background indexing."""
    canonical = canonicalize_url(str(payload.website_url))
    host = (urlparse(canonical).hostname or "").lower()
    if not host:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="website_url is missing a valid hostname.",
        )

    allowed_domains = payload.allowed_domains or [host]
    if not _host_matches_allowlist(host, allowed_domains):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="website_url host must match allowed_domains.",
        )

    rec = website_repo.upsert_website_link(
        organization_id=auth.organization_id,
        portal_id=payload.portal_id,
        tender_id=payload.tender_id,
        created_by_user_id=auth.user_id,
        name=payload.name.strip(),
        website_url=canonical,
        allowed_domains=allowed_domains,
        scraper_config=payload.scraper_config,
        sync_interval_hours=payload.sync_interval_hours,
    )
    return _to_website_out(rec)


@router.get("", response_model=list[WebsiteLinkOut])
def list_website_links(
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    website_repo: WebsiteRepositoryProtocol = Depends(get_website_repo),  # noqa: B008
) -> list[WebsiteLinkOut]:
    """List DB-stored website links and their 4-hour sync status."""
    return [_to_website_out(r) for r in website_repo.list_website_links(auth.organization_id)]


@router.post("/sync-due", response_model=list[WebsiteSyncResultOut])
def sync_due_websites(
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    website_repo: WebsiteRepositoryProtocol = Depends(get_website_repo),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
    http_client: SafeHttpClient = Depends(get_http_client),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
    embed_fn: EmbedFn = Depends(get_embed_fn),  # noqa: B008
    category_repo: CategoryRepositoryProtocol | None = Depends(  # noqa: B008
        get_optional_category_repo
    ),
) -> list[WebsiteSyncResultOut]:
    """Fetch all due website URLs for the organization and update changed indexes."""
    due = website_repo.list_due_website_links(organization_id=auth.organization_id)
    keyword_map = category_repo.get_keyword_map() if category_repo else None
    results: list[WebsiteSyncResultOut] = []
    for link in due:
        results.append(
            sync_single_website(
                organization_id=auth.organization_id,
                website_id=link.id,
                user_id=auth.user_id,
                website_repo=website_repo,
                tender_repo=tender_repo,
                ingestion_repo=ingestion_repo,
                http_client=http_client,
                embed_fn=embed_fn,
                embedding_model_name=settings.embedding_model,
                category_keywords=keyword_map,
            )
        )
    return results


@router.post("/{website_id}/sync", response_model=WebsiteSyncResultOut)
def sync_website_now(
    website_id: UUID,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    website_repo: WebsiteRepositoryProtocol = Depends(get_website_repo),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
    http_client: SafeHttpClient = Depends(get_http_client),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
    embed_fn: EmbedFn = Depends(get_embed_fn),  # noqa: B008
    category_repo: CategoryRepositoryProtocol | None = Depends(  # noqa: B008
        get_optional_category_repo
    ),
) -> WebsiteSyncResultOut:
    """Immediately fetch a DB-stored website URL and swap the active index if changed."""
    keyword_map = category_repo.get_keyword_map() if category_repo else None
    try:
        return sync_single_website(
            organization_id=auth.organization_id,
            website_id=website_id,
            user_id=auth.user_id,
            website_repo=website_repo,
            tender_repo=tender_repo,
            ingestion_repo=ingestion_repo,
            http_client=http_client,
            embed_fn=embed_fn,
            embedding_model_name=settings.embedding_model,
            category_keywords=keyword_map,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
