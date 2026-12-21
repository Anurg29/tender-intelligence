from fastapi import APIRouter, Depends, Query, status

from app.api.v1.deps import get_category_repo, get_scoped_category_repo
from app.core.auth import AuthContext, get_auth_context
from app.domain.models import CategoryMasterRecord
from app.modules.categories.repository import CategoryRepositoryProtocol
from app.modules.categories.schemas import CategoryMasterOut, CategoryMasterUpsert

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
    active_only: bool = Query(default=True),
    category_repo: CategoryRepositoryProtocol = Depends(get_category_repo),  # noqa: B008
) -> list[CategoryMasterOut]:
    """List tender categories and keyword rules stored in category_master."""
    return [_to_category_out(c) for c in category_repo.list_categories(active_only=active_only)]


@router.post("", response_model=CategoryMasterOut, status_code=status.HTTP_200_OK)
def upsert_category_master(
    payload: CategoryMasterUpsert,
    _auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    category_repo: CategoryRepositoryProtocol = Depends(get_scoped_category_repo),  # noqa: B008
) -> CategoryMasterOut:
    """Create or update a tender category and its classification keywords in category_master."""
    rec, _created = category_repo.upsert_category(
        slug=payload.slug,
        display_name=payload.display_name,
        description=payload.description,
        keywords=payload.keywords,
        is_active=payload.is_active,
        sort_order=payload.sort_order,
    )
    return _to_category_out(rec)
