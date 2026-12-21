"""Evidence-backed, guardrail-enforced AI Agent RAG endpoint (Groq / Gemini / Extractive)."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.v1.deps import get_app_settings, get_db_session, get_ingestion_repo, get_query_embed_fn
from app.core.auth import AuthContext, get_auth_context
from app.core.config import Settings
from app.core.rate_limit import rate_limit
from app.infrastructure.ai.embeddings import EmbedFn
from app.modules.ask_ai.guardrails import check_input_guardrails
from app.modules.ask_ai.llm_gateway import LlmProviderProtocol, select_llm_provider_chain
from app.modules.ask_ai.orchestrator import run_rag_agent
from app.modules.ask_ai.schemas import RagQueryRequest, RagQueryResponse
from app.modules.ask_ai.vector_repository import SqlAlchemyVectorRepository, VectorChunkMatch
from app.modules.websites.ingestion_repository import IngestionRepositoryProtocol

router = APIRouter(prefix="/rag", tags=["rag"])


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
    settings: Settings = Depends(get_app_settings),  # noqa: B008
) -> RagQueryResponse:
    """Run guarded RAG compliance agent with structured citations & Indian procurement laws."""
    # Pre-check input guardrail before spending embedding compute on adversarial prompts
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
        )

    vector_repo = getattr(request.app.state, "vector_repo", None)
    if vector_repo is None:
        if session is None:
            raise RuntimeError("Database session is required for RAG retrieval.")
        vector_repo = SqlAlchemyVectorRepository(session)

    query_embedding = query_embed_fn([pre_check.sanitized_question])[0]
    hits: list[VectorChunkMatch] = vector_repo.hybrid_search_rrf(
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
        hits = [hit for hit in hits if hit.document_version_id in permitted]

    return run_rag_agent(
        organization_id=auth.organization_id,
        user_id=auth.user_id,
        tender_id=payload.tender_id,
        question=payload.question,
        hits=hits,
        provider=provider,
        fallback_providers=fallbacks,
        min_cosine_similarity=settings.rag_min_cosine_similarity,
        max_citations=payload.max_citations,
        ingestion_repo=ingestion_repo,
    )
