from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import Engine, text

from app.api.v1.deps import get_db_engine

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(
    engine: Engine | None = Depends(get_db_engine),  # noqa: B008
) -> dict[str, str]:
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
