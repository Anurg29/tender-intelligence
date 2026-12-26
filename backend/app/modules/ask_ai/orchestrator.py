import logging
import re
from uuid import UUID

import httpx

from app.modules.ask_ai.guardrails import check_input_guardrails, verify_grounded_output
from app.modules.ask_ai.llm_gateway import ExtractiveFallbackProvider, LlmProviderProtocol
from app.modules.ask_ai.policy_rules import match_applicable_rules
from app.modules.ask_ai.prompts import TENDER_GUARD_SYSTEM_PROMPT, build_grounded_user_prompt
from app.modules.ask_ai.schemas import ComplianceRuleOut, RagQueryResponse
from app.modules.ask_ai.vector_repository import VectorChunkMatch
from app.modules.websites.ingestion_repository import IngestionRepositoryProtocol

logger = logging.getLogger(__name__)

_QUERY_STOPWORDS = {
    "what",
    "which",
    "where",
    "when",
    "does",
    "this",
    "that",
    "with",
    "from",
    "have",
    "about",
    "there",
    "the",
    "for",
    "and",
    "are",
    "can",
    "how",
    "why",
    "you",
    "our",
    "should",
    "could",
    "would",
    "please",
    "tell",
    "give",
}


def filter_and_rerank_hits(
    *,
    question: str,
    hits: list[VectorChunkMatch],
    min_cosine_similarity: float = 0.0,
) -> list[VectorChunkMatch]:
    """Filter low-cosine noise chunks and boost chunks matching asked procurement terms."""
    if not hits:
        return []

    q_terms = {
        tok
        for tok in re.findall(r"[a-z0-9]+", question.lower())
        if len(tok) > 2 and tok not in _QUERY_STOPWORDS
    }
    scored: list[tuple[int, float, VectorChunkMatch]] = []
    for hit in hits:
        body_l = f"{hit.section_path or ''} {hit.content}".lower()
        overlap = sum(1 for tok in q_terms if tok in body_l)
        if (
            min_cosine_similarity > 0.0
            and hit.cosine_similarity is not None
            and hit.cosine_similarity < min_cosine_similarity
            and overlap == 0
        ):
            continue
        is_doc = 1 if hit.document_version_id is not None else 0
        boost = hit.score + (0.015 * overlap) + (0.01 * (hit.cosine_similarity or 0.0))
        scored.append((is_doc, boost, hit))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [hit for _, _, hit in scored]


def run_rag_agent(
    *,
    organization_id: UUID,
    user_id: UUID | None,
    tender_id: UUID | None,
    question: str,
    hits: list[VectorChunkMatch],
    provider: LlmProviderProtocol,
    ingestion_repo: IngestionRepositoryProtocol | None = None,
    fallback_providers: list[LlmProviderProtocol] | None = None,
    min_cosine_similarity: float = 0.0,
    max_citations: int | None = None,
    max_handoffs: int = 3,
    retrieval_mode: str = "hybrid",
) -> RagQueryResponse:
    """Execute 4-stage guarded handoff (Input Router -> Reranker -> Specialist LLM -> Verifier)."""
    # Stage 1: Guardrail & Intent Router Agent
    in_check = check_input_guardrails(question)
    if not in_check.allowed:
        if ingestion_repo is not None:
            ingestion_repo.log_activity(
                organization_id=organization_id,
                user_id=user_id,
                action="rag.blocked",
                entity_type="tender",
                entity_id=tender_id,
                tender_id=tender_id,
                details={"flags": in_check.flags},
            )
        return RagQueryResponse(
            status="insufficient_evidence",
            answer=in_check.blocked_reason or "Request blocked by safety guardrails.",
            citations=[],
            guardrail_flags=in_check.flags,
            provider_used="guardrail",
        )

    # Stage 2: Evidence Relevance Gate & Clause Reranker Agent
    filtered_hits = filter_and_rerank_hits(
        question=in_check.sanitized_question,
        hits=hits,
        min_cosine_similarity=min_cosine_similarity,
    )
    if max_citations is not None:
        filtered_hits = filtered_hits[:max_citations]

    if not filtered_hits:
        return RagQueryResponse(
            status="insufficient_evidence",
            answer="Insufficient authorized evidence was found in the current document versions.",
            citations=[],
            guardrail_flags=[*in_check.flags, "no_evidence_retrieved"],
            provider_used="retrieval_gate",
        )

    matched_rules = match_applicable_rules(
        question=in_check.sanitized_question, hits=filtered_hits
    )
    user_prompt = build_grounded_user_prompt(
        question=in_check.sanitized_question,
        hits=filtered_hits,
        rules=matched_rules,
        intent=in_check.intent,
    )

    # Stage 3: Specialist Synthesis Agent with bounded provider fallback handoff
    flags = [*in_check.flags, f"route:{in_check.intent}"]
    candidates: list[LlmProviderProtocol] = [provider, *(fallback_providers or [])]
    if not any(isinstance(c, ExtractiveFallbackProvider) for c in candidates):
        candidates.append(ExtractiveFallbackProvider())
    candidates = candidates[: max(1, max_handoffs)]

    used_provider = candidates[-1]
    raw_payload: dict[str, object] | None = None
    for idx, candidate in enumerate(candidates):
        try:
            raw_payload = candidate.generate_structured_answer(
                system_prompt=TENDER_GUARD_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                question=in_check.sanitized_question,
                hits=filtered_hits,
                rules=matched_rules,
            )
            used_provider = candidate
            if idx > 0:
                flags.append("llm_handoff_fallback")
            break
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            logger.warning("LLM provider %s failed; handing off: %s", candidate, exc)

    if raw_payload is None:
        flags.append("llm_fallback_extractive")
        used_provider = ExtractiveFallbackProvider()
        raw_payload = used_provider.generate_structured_answer(
            system_prompt=TENDER_GUARD_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            question=in_check.sanitized_question,
            hits=filtered_hits,
            rules=matched_rules,
        )

    # Stage 4: Fail-Closed Output Verifier Agent
    verified = verify_grounded_output(
        raw_payload=raw_payload,
        valid_hits=filtered_hits,
        matched_rules=matched_rules,
        initial_flags=flags,
    )

    if ingestion_repo is not None:
        ingestion_repo.log_activity(
            organization_id=organization_id,
            user_id=user_id,
            action="rag.answered" if verified.status == "answered" else "rag.abstained",
            entity_type="tender",
            entity_id=tender_id,
            tender_id=tender_id,
            details={
                "provider_used": used_provider.provider_name,
                "citation_count": len(verified.citations),
                "flags": verified.guardrail_flags,
            },
        )

    return RagQueryResponse(
        status=verified.status,
        answer=verified.answer,
        citations=verified.citations,
        summary_points=verified.summary_points,
        compliance_rules=[
            ComplianceRuleOut(
                rule_code=r.rule_code,
                title=r.title,
                applies=r.applies,
                explanation=r.explanation,
            )
            for r in verified.compliance_rules
        ],
        warnings=verified.warnings,
        provider_used=used_provider.provider_name,
        retrieval_mode=retrieval_mode,
        guardrail_flags=verified.guardrail_flags,
    )
