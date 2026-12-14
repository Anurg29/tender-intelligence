from fastapi import APIRouter, Depends, HTTPException, status

from app.api.v1.deps import get_category_repo, get_org_repo
from app.core.auth import AuthContext, get_auth_context
from app.domain.models import OrganizationRecord
from app.repositories.category_repo import CategoryRepositoryProtocol
from app.repositories.org_repo import OrganizationRepositoryProtocol
from app.schemas.organization import OrganizationOut, OrganizationProfileUpdate

router = APIRouter(prefix="/organizations", tags=["organizations"])


def _to_org_out(org: OrganizationRecord) -> OrganizationOut:
    return OrganizationOut(
        id=org.id,
        name=org.name,
        business_categories=org.business_categories,
        preferred_states=org.preferred_states,
        annual_turnover_inr=org.annual_turnover_inr,
        is_msme_registered=org.is_msme_registered,
        max_emd_inr=org.max_emd_inr,
        created_at=org.created_at,
        updated_at=org.updated_at,
    )


@router.get("/categories", response_model=list[str])
def list_supported_categories(
    category_repo: CategoryRepositoryProtocol = Depends(get_category_repo),  # noqa: B008
) -> list[str]:
    """Return active tender category slugs stored in category_master."""
    return [c.slug for c in category_repo.list_categories(active_only=True)]


@router.get("/me", response_model=OrganizationOut)
def get_my_organization(
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    org_repo: OrganizationRepositoryProtocol = Depends(get_org_repo),  # noqa: B008
) -> OrganizationOut:
    """Get the authenticated organization's MSME business profile."""
    org = org_repo.get_organization(auth.organization_id)
    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found.",
        )
    return _to_org_out(org)


@router.patch("/me", response_model=OrganizationOut)
def update_my_organization_profile(
    payload: OrganizationProfileUpdate,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    org_repo: OrganizationRepositoryProtocol = Depends(get_org_repo),  # noqa: B008
) -> OrganizationOut:
    """Update business categories, preferred states, and MSME limits for suggestions."""
    try:
        updated = org_repo.update_profile(
            auth.organization_id,
            name=payload.name,
            business_categories=payload.business_categories,
            preferred_states=payload.preferred_states,
            annual_turnover_inr=payload.annual_turnover_inr,
            is_msme_registered=payload.is_msme_registered,
            max_emd_inr=payload.max_emd_inr,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return _to_org_out(updated)
