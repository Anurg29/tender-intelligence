from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import Engine, text

from app.api.v1.deps import get_app_settings, get_db_engine
from app.core.config import Settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(
    engine: Engine | None = Depends(get_db_engine),  # noqa: B008
) -> dict[str, str]:
    """Liveness check (plus quick DB connectivity status)."""
    if engine is None:
        return {"status": "ok", "database": "unconfigured"}
    try:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT 1")).scalar_one()
            if row == 1:
                return {"status": "ok", "database": "connected"}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connectivity check failed.",
        ) from exc
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Database ping failed.",
    )


@router.get("/health/ready")
def readiness_check(
    engine: Engine | None = Depends(get_db_engine),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
) -> dict[str, str]:
    """Readiness check verifying required runtime dependencies before serving traffic."""
    if settings.app_env == "production":
        if not settings.database_url:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="DATABASE_URL is not configured.",
            )
        if not settings.supabase_jwt_secret:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="SUPABASE_JWT_SECRET is not configured.",
            )
    if engine is None:
        return {"status": "ready", "database": "unconfigured", "env": settings.app_env}
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1")).scalar_one()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database readiness check failed.",
        ) from exc
    return {"status": "ready", "database": "connected", "env": settings.app_env}
