"""Evidence-backed, guardrail-enforced AI Agent RAG endpoint (Groq / Gemini / Extractive)."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.agents.guardrails import check_input_guardrails
from app.agents.llm_provider import LlmProviderProtocol, select_llm_provider
from app.agents.orchestrator import run_rag_agent
from app.api.v1.deps import get_app_settings, get_db_session, get_ingestion_repo, get_query_embed_fn
from app.core.auth import AuthContext, get_auth_context
from app.core.config import Settings
from app.repositories.ingestion_repo import IngestionRepositoryProtocol
from app.repositories.vector_repo import SqlAlchemyVectorRepository, VectorChunkMatch
from app.schemas.rag import RagQueryRequest, RagQueryResponse
from app.workers.sync_service import EmbedFn

router = APIRouter(prefix="/rag", tags=["rag"])


@router.post("/query", response_model=RagQueryResponse)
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
    provider: LlmProviderProtocol = (
        getattr(request.app.state, "llm_provider", None) or select_llm_provider(settings)
    )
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
        hits=hits[: payload.max_citations],
        provider=provider,
        ingestion_repo=ingestion_repo,
    )
