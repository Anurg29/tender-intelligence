import logging
from uuid import UUID

import httpx

from app.agents.guardrails import check_input_guardrails, verify_grounded_output
from app.agents.llm_provider import ExtractiveFallbackProvider, LlmProviderProtocol
from app.agents.policy_rules import match_applicable_rules
from app.agents.prompts import TENDER_GUARD_SYSTEM_PROMPT, build_grounded_user_prompt
from app.repositories.ingestion_repo import IngestionRepositoryProtocol
from app.repositories.vector_repo import VectorChunkMatch
from app.schemas.rag import ComplianceRuleOut, RagQueryResponse

logger = logging.getLogger(__name__)


def run_rag_agent(
    *,
    organization_id: UUID,
    user_id: UUID | None,
    tender_id: UUID | None,
    question: str,
    hits: list[VectorChunkMatch],
    provider: LlmProviderProtocol,
    ingestion_repo: IngestionRepositoryProtocol | None = None,
) -> RagQueryResponse:
    """Execute end-to-end guarded RAG pipeline (Input Gate -> Law Rules -> LLM -> Verifier)."""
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

    if not hits:
        return RagQueryResponse(
            status="insufficient_evidence",
            answer="Insufficient authorized evidence was found in the current document versions.",
            citations=[],
            guardrail_flags=[*in_check.flags, "no_evidence_retrieved"],
            provider_used="retrieval_gate",
        )

    matched_rules = match_applicable_rules(question=in_check.sanitized_question, hits=hits)
    user_prompt = build_grounded_user_prompt(
        question=in_check.sanitized_question,
        hits=hits,
        rules=matched_rules,
    )

    flags = list(in_check.flags)
    used_provider = provider
    try:
        raw_payload = provider.generate_structured_answer(
            system_prompt=TENDER_GUARD_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            question=in_check.sanitized_question,
            hits=hits,
            rules=matched_rules,
        )
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        logger.warning("Primary LLM provider %s failed cleanly; falling back: %s", provider, exc)
        flags.append("llm_fallback_extractive")
        used_provider = ExtractiveFallbackProvider()
        raw_payload = used_provider.generate_structured_answer(
            system_prompt=TENDER_GUARD_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            question=in_check.sanitized_question,
            hits=hits,
            rules=matched_rules,
        )

    verified = verify_grounded_output(
        raw_payload=raw_payload,
        valid_hits=hits,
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
        guardrail_flags=verified.guardrail_flags,
    )
