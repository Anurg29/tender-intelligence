from fastapi import APIRouter

from app.api.v1 import health, ingestion, tenders

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(tenders.router)
api_v1_router.include_router(ingestion.router)
