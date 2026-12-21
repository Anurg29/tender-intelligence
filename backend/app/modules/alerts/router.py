from fastapi import APIRouter, Depends, Query

from app.api.v1.deps import get_reporting_repo
from app.core.auth import AuthContext, get_auth_context
from app.modules.alerts.schemas import AlertsListOut
from app.modules.analytics.repository import ReportingRepositoryProtocol

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("", response_model=AlertsListOut)
def list_organization_alerts(
    limit: int = Query(default=20, ge=1, le=50),  # noqa: B008
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    reporting_repo: ReportingRepositoryProtocol = Depends(get_reporting_repo),  # noqa: B008
) -> AlertsListOut:
    """List approaching tender deadlines and recent sync/activity notifications."""
    return reporting_repo.get_alerts(auth.organization_id, limit=limit)
