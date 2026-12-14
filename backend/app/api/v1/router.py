from fastapi import APIRouter

from app.api.v1 import (
    auth,
    bids,
    categories,
    documents,
    health,
    ingestion,
    organizations,
    tenders,
    websites,
)

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(categories.router)
api_v1_router.include_router(organizations.router)
api_v1_router.include_router(tenders.router)
api_v1_router.include_router(documents.router)
api_v1_router.include_router(bids.router)
api_v1_router.include_router(ingestion.router)
api_v1_router.include_router(websites.router)
