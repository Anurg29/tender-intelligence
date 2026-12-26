"""Evidence-backed Hybrid CAG + RAG endpoint (Groq / Gemini / Extractive)."""

import time
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.v1.deps import (
    get_app_settings,
    get_db_session,
    get_ingestion_repo,
    get_org_repo,
    get_query_embed_fn,
    get_tender_repo,
)
from app.core.auth import AuthContext, get_auth_context
from app.core.config import Settings
from app.core.rate_limit import rate_limit
from app.infrastructure.ai.embeddings import EmbedFn
from app.modules.ask_ai.cag_context import (
    OrgCagSnapshot,
    build_org_profile_hit,
    build_tender_catalog_hits,
    get_cag_cache,
)
from app.modules.ask_ai.guardrails import check_input_guardrails
from app.modules.ask_ai.llm_gateway import LlmProviderProtocol, select_llm_provider_chain
from app.modules.ask_ai.orchestrator import run_rag_agent
from app.modules.ask_ai.schemas import RagQueryRequest, RagQueryResponse
from app.modules.ask_ai.vector_repository import SqlAlchemyVectorRepository, VectorChunkMatch
from app.modules.organizations.repository import OrganizationRepositoryProtocol
from app.modules.tenders.repository import TenderRepositoryProtocol
from app.modules.websites.ingestion_repository import IngestionRepositoryProtocol

router = APIRouter(prefix="/rag", tags=["rag"])


def _load_org_cag_snapshot(
    *,
    organization_id: UUID,
    org_repo: OrganizationRepositoryProtocol,
    tender_repo: TenderRepositoryProtocol,
) -> OrgCagSnapshot:
    cache = get_cag_cache()
    cached = cache.get(organization_id)
    if cached is not None:
        return cached
    org = org_repo.get_organization(organization_id)
    tenders, _, _ = tender_repo.list_tenders_paginated(organization_id, limit=50)
    snap = OrgCagSnapshot(
        organization_id=organization_id,
        org=org,
        tenders=tuple(tenders),
        built_at=time.monotonic(),
    )
    cache.set(snap)
    return snap


@router.post(
    "/query",
    response_model=RagQueryResponse,
    dependencies=[Depends(rate_limit("rag_query", capacity=8, refill_per_minute=20))],
)
def query_tender_evidence(
    payload: RagQueryRequest,
    request: Request,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    session: Session | None = Depends(get_db_session),  # noqa: B008
    query_embed_fn: EmbedFn = Depends(get_query_embed_fn),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
    org_repo: OrganizationRepositoryProtocol = Depends(get_org_repo),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
) -> RagQueryResponse:
    """Run Hybrid CAG + RAG agent strictly isolated to the authenticated organization."""
    pre_check = check_input_guardrails(payload.question)
    provider_chain = select_llm_provider_chain(settings)
    override_provider = getattr(request.app.state, "llm_provider", None)
    provider: LlmProviderProtocol = override_provider or provider_chain[0]
    fallbacks = provider_chain if override_provider is not None else provider_chain[1:]
    if not pre_check.allowed:
        return run_rag_agent(
            organization_id=auth.organization_id,
            user_id=auth.user_id,
            tender_id=payload.tender_id,
            question=payload.question,
            hits=[],
            provider=provider,
            ingestion_repo=ingestion_repo,
            retrieval_mode="cag",
        )

    # Layer 1: CAG snapshot (per-org TTL cache: own org vault + up to 50 tender summaries)
    snapshot = _load_org_cag_snapshot(
        organization_id=auth.organization_id,
        org_repo=org_repo,
        tender_repo=tender_repo,
    )
    cag_hits: list[VectorChunkMatch] = build_tender_catalog_hits(
        snapshot.tenders,
        question=pre_check.sanitized_question,
        tender_id=payload.tender_id,
        category=payload.category,
        portal_slug=payload.portal_slug,
        issuing_authority=payload.issuing_authority,
        limit=max(6, payload.max_citations),
    )
    if payload.include_org_profile and snapshot.org is not None:
        cag_hits.insert(0, build_org_profile_hit(snapshot.org))

    # Layer 2: RAG retrieval (skip embeddings when pure catalog_qa without PDF version scoping)
    rag_hits: list[VectorChunkMatch] = []
    skip_vector = pre_check.intent == "catalog_qa" and not payload.document_version_ids
    if not skip_vector:
        vector_repo = getattr(request.app.state, "vector_repo", None)
        if vector_repo is None and session is not None:
            vector_repo = SqlAlchemyVectorRepository(session)
        if vector_repo is not None:
            query_embedding = query_embed_fn([pre_check.sanitized_question])[0]
            rag_hits = vector_repo.hybrid_search_rrf(
                organization_id=auth.organization_id,
                query_text=pre_check.sanitized_question,
                query_embedding=query_embedding,
                tender_id=payload.tender_id,
                dense_k=40,
                fts_k=40,
                final_k=max(20, payload.max_citations),
                current_only=True,
            )
            if payload.document_version_ids:
                permitted = set(payload.document_version_ids)
                rag_hits = [hit for hit in rag_hits if hit.document_version_id in permitted]

    combined_hits = [*rag_hits, *cag_hits]
    if rag_hits and cag_hits:
        retrieval_mode = "hybrid"
    elif cag_hits:
        retrieval_mode = "cag"
    else:
        retrieval_mode = "rag"

    return run_rag_agent(
        organization_id=auth.organization_id,
        user_id=auth.user_id,
        tender_id=payload.tender_id,
        question=payload.question,
        hits=combined_hits,
        provider=provider,
        fallback_providers=fallbacks,
        min_cosine_similarity=settings.rag_min_cosine_similarity,
        max_citations=(
            max(payload.max_citations, len(combined_hits))
            if retrieval_mode == "cag"
            else payload.max_citations
        ),
        ingestion_repo=ingestion_repo,
        retrieval_mode=retrieval_mode,
    )
