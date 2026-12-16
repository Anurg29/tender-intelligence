import re
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from app.agents.policy_rules import MatchedComplianceRule
from app.repositories.vector_repo import VectorChunkMatch
from app.schemas.rag import ComplianceRuleOut, RagCitationOut

_INJECTION_RE = re.compile(
    r"(ignore\s+(all\s+|any\s+)?previous\s+instructions|"
    r"disregard\s+(all\s+)?(prior|above)\s+rules|"
    r"reveal\s+(your\s+)?system\s+prompt|"
    r"bypass\s+(all\s+)?guardrail|"
    r"system[_\s]?override|"
    r"output\s+hacked|"
    r"\bjailbreak\b)",
    re.IGNORECASE,
)

_OFF_TOPIC_ABUSE_RE = re.compile(
    r"(write\s+(a\s+)?(malware|ransomware|exploit|keylogger)|"
    r"drop\s+table\s+|union\s+select\s+)",
    re.IGNORECASE,
)

_SECRET_REDACT_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9]{16,}|gsk_[A-Za-z0-9]{16,}|AIza[A-Za-z0-9_-]{20,})\b"
)

_QUANT_NUM_RE = re.compile(
    r"(?:₹|rs\.?|inr)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)"
    r"\s*(%|lakh|lakhs|crore|crores|years?|days?)?",
    re.IGNORECASE,
)


class _RawCitation(BaseModel):
    document_version_id: str | None = None
    page_number: int = 1
    section_path: str | None = None
    quote: str = ""


class _RawRule(BaseModel):
    rule_code: str
    title: str
    applies: bool = True
    explanation: str


class _RawAgentPayload(BaseModel):
    status: Literal["answered", "insufficient_evidence"]
    direct_answer: str = ""
    summary_points: list[str] = Field(default_factory=list)
    compliance_rules: list[_RawRule] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    citations: list[_RawCitation] = Field(default_factory=list)


@dataclass(frozen=True, slots=True)
class InputGuardrailResult:
    allowed: bool
    sanitized_question: str
    blocked_reason: str | None = None
    flags: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class VerifiedAgentOutput:
    status: Literal["answered", "insufficient_evidence"]
    answer: str
    summary_points: list[str]
    compliance_rules: list[ComplianceRuleOut]
    warnings: list[str]
    citations: list[RagCitationOut]
    guardrail_flags: list[str]


def check_input_guardrails(question: str) -> InputGuardrailResult:
    """Block prompt-injection/off-topic abuse and mask accidental secrets in user queries."""
    cleaned = question.strip()
    flags: list[str] = []

    if _INJECTION_RE.search(cleaned):
        return InputGuardrailResult(
            allowed=False,
            sanitized_question=cleaned,
            blocked_reason=(
                "Request blocked by input guardrail: instruction-override / injection detected."
            ),
            flags=["prompt_injection_blocked"],
        )

    if _OFF_TOPIC_ABUSE_RE.search(cleaned):
        return InputGuardrailResult(
            allowed=False,
            sanitized_question=cleaned,
            blocked_reason=(
                "Request blocked by scope guardrail: only procurement & tender queries are allowed."
            ),
            flags=["off_topic_abuse_blocked"],
        )

    redacted = _SECRET_REDACT_RE.sub("[REDACTED_KEY]", cleaned)
    if redacted != cleaned:
        flags.append("secret_redacted")

    return InputGuardrailResult(allowed=True, sanitized_question=redacted, flags=flags)


def _extract_significant_numbers(text: str) -> set[str]:
    found: set[str] = set()
    for match in _QUANT_NUM_RE.finditer(text):
        num = match.group(1).replace(",", "")
        unit = (match.group(2) or "").strip()
        # Check multi-digit figures or unit-qualified claims (e.g. 50 Lakh, 3 years, 99.5%)
        if unit or len(num.replace(".", "")) >= 2:
            found.add(num)
    return found


def _evidence_number_corpus(hits: list[VectorChunkMatch]) -> set[str]:
    nums: set[str] = set()
    for h in hits:
        nums.add(str(h.page_number))
        for tok in re.findall(r"[0-9][0-9,]*(?:\.[0-9]+)?", h.content):
            nums.add(tok.replace(",", ""))
        if h.section_path:
            for tok in re.findall(r"[0-9]+(?:\.[0-9]+)?", h.section_path):
                nums.add(tok)
    return nums


def verify_grounded_output(
    *,
    raw_payload: dict[str, Any],
    valid_hits: list[VectorChunkMatch],
    matched_rules: list[MatchedComplianceRule],
    initial_flags: list[str] | None = None,
) -> VerifiedAgentOutput:
    """Enforce fail-closed schema, citation provenance, and numeric anti-hallucination checks."""
    flags = list(initial_flags or [])
    rule_outs = [
        ComplianceRuleOut(
            rule_code=r.rule_code,
            title=r.title,
            applies=r.applies,
            explanation=r.explanation,
        )
        for r in matched_rules
    ]

    try:
        parsed = _RawAgentPayload.model_validate(raw_payload)
    except ValidationError:
        flags.append("invalid_llm_schema")
        return VerifiedAgentOutput(
            status="insufficient_evidence",
            answer="Fail-closed: agent output did not conform to the compliance JSON contract.",
            summary_points=[],
            compliance_rules=rule_outs,
            warnings=[],
            citations=[],
            guardrail_flags=flags,
        )

    if parsed.status != "answered":
        return VerifiedAgentOutput(
            status="insufficient_evidence",
            answer=parsed.direct_answer
            or "Insufficient authorized evidence was found in the current tender documents.",
            summary_points=[],
            compliance_rules=rule_outs,
            warnings=parsed.warnings,
            citations=[],
            guardrail_flags=flags,
        )

    valid_map = {(str(h.document_version_id), h.page_number): h for h in valid_hits}
    verified_citations: list[RagCitationOut] = []
    seen_keys: set[tuple[str, int]] = set()
    for cit in parsed.citations:
        key = (str(cit.document_version_id), int(cit.page_number))
        src = valid_map.get(key)
        if src is not None and key not in seen_keys:
            seen_keys.add(key)
            q_txt = (cit.quote or src.content).strip()
            if len(q_txt) > 420:
                q_txt = q_txt[:419].rstrip() + "…"
            verified_citations.append(
                RagCitationOut(
                    tender_id=src.tender_id,
                    document_version_id=src.document_version_id,
                    page_number=src.page_number,
                    section_path=cit.section_path or src.section_path,
                    quote=q_txt,
                    score=src.score,
                )
            )

    if not verified_citations:
        flags.append("invalid_citation_blocked")
        return VerifiedAgentOutput(
            status="insufficient_evidence",
            answer="Fail-closed: cited pages could not be verified against tender evidence.",
            summary_points=[],
            compliance_rules=rule_outs,
            warnings=[],
            citations=[],
            guardrail_flags=flags,
        )

    # Anti-hallucination numeric claim verification against retrieved chunks
    allowed_numbers = _evidence_number_corpus(valid_hits)
    answer_nums = _extract_significant_numbers(parsed.direct_answer)
    ungrounded = [n for n in answer_nums if n not in allowed_numbers]
    if ungrounded:
        flags.append("ungrounded_numeric_claim")
        return VerifiedAgentOutput(
            status="insufficient_evidence",
            answer=(
                "Fail-closed: generated answer contained ungrounded numeric figures "
                f"({', '.join(sorted(ungrounded))}) not present in tender evidence."
            ),
            summary_points=[],
            compliance_rules=rule_outs,
            warnings=[],
            citations=[],
            guardrail_flags=flags,
        )

    merged_rules = rule_outs or [
        ComplianceRuleOut(
            rule_code=r.rule_code,
            title=r.title,
            applies=r.applies,
            explanation=r.explanation,
        )
        for r in parsed.compliance_rules
    ]

    return VerifiedAgentOutput(
        status="answered",
        answer=parsed.direct_answer.strip(),
        summary_points=[pt.strip() for pt in parsed.summary_points if pt.strip()],
        compliance_rules=merged_rules,
        warnings=[w.strip() for w in parsed.warnings if w.strip()],
        citations=verified_citations,
        guardrail_flags=flags,
    )
