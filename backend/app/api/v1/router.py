from fastapi import APIRouter

from app.api.v1 import health
from app.modules.alerts.router import router as alerts_router
from app.modules.ask_ai.router import router as ask_ai_router
from app.modules.auth.router import router as auth_router
from app.modules.bid_management.router import router as bids_router
from app.modules.boq.router import router as boq_router
from app.modules.categories.router import router as categories_router
from app.modules.documents.router import router as documents_router
from app.modules.organizations.router import router as organizations_router
from app.modules.tenders.router import router as tenders_router
from app.modules.websites.ingestion_router import router as ingestion_router
from app.modules.websites.router import router as websites_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(alerts_router)
api_v1_router.include_router(categories_router)
api_v1_router.include_router(organizations_router)
api_v1_router.include_router(tenders_router)
api_v1_router.include_router(documents_router)
api_v1_router.include_router(bids_router)
api_v1_router.include_router(boq_router)
api_v1_router.include_router(ingestion_router)
api_v1_router.include_router(websites_router)
api_v1_router.include_router(ask_ai_router)
