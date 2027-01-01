from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import JSONResponse

from app.api.v1.deps import get_category_repo, get_scoped_category_repo
from app.core.auth import AuthContext, get_auth_context
from app.domain.models import CategoryMasterRecord
from app.modules.categories.repository import CategoryRepositoryProtocol
from app.modules.categories.schemas import CategoryMasterOut, CategoryMasterUpsert
from app.shared.cache import etag_matches, get_cache_from_request, make_etag

router = APIRouter(prefix="/categories", tags=["categories"])


def _to_category_out(rec: CategoryMasterRecord) -> CategoryMasterOut:
    return CategoryMasterOut(
        id=rec.id,
        slug=rec.slug,
        display_name=rec.display_name,
        description=rec.description,
        keywords=rec.keywords,
        is_active=rec.is_active,
        sort_order=rec.sort_order,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


@router.get("", response_model=list[CategoryMasterOut])
def list_category_master(
    request: Request,
    active_only: bool = Query(default=True),
    category_repo: CategoryRepositoryProtocol = Depends(get_category_repo),  # noqa: B008
) -> Response:
    """List tender categories with L2 (memory) + L3 (Upstash Redis) cache and ETag."""
    cache_key = f"categories:active={active_only}"
    cache = get_cache_from_request(request)
    payload: list[dict[str, object]] | None = None
    tier = "MISS"
    if cache is not None:
        cached, tier = cache.get(cache_key)
        if isinstance(cached, list):
            payload = cached

    if payload is None:
        rows = [_to_category_out(c).model_dump(mode="json") for c in category_repo.list_categories(active_only=active_only)]
        payload = rows
        if cache is not None:
            cache.set(cache_key, payload, l2_ttl=300, l3_ttl=3600)

    etag = make_etag(payload)
    headers = {
        "ETag": etag,
        "Cache-Control": "public, max-age=300, stale-while-revalidate=600",
        "X-Cache-Tier": tier,
    }
    if etag_matches(request, etag):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    return JSONResponse(content=payload, headers=headers)


@router.post("", response_model=CategoryMasterOut, status_code=status.HTTP_200_OK)
def upsert_category_master(
    request: Request,
    payload: CategoryMasterUpsert,
    _auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    category_repo: CategoryRepositoryProtocol = Depends(get_scoped_category_repo),  # noqa: B008
) -> CategoryMasterOut:
    """Create or update a tender category and invalidate L2/L3 category caches."""
    rec, _created = category_repo.upsert_category(
        slug=payload.slug,
        display_name=payload.display_name,
        description=payload.description,
        keywords=payload.keywords,
        is_active=payload.is_active,
        sort_order=payload.sort_order,
    )
    cache = get_cache_from_request(request)
    if cache is not None:
        cache.invalidate("categories:active=True")
        cache.invalidate("categories:active=False")
    return _to_category_out(rec)
