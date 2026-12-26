import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from app.modules.ask_ai.policy_rules import MatchedComplianceRule
from app.modules.ask_ai.schemas import ComplianceRuleOut, RagCitationOut
from app.modules.ask_ai.vector_repository import VectorChunkMatch
from app.modules.eligibility.rules import collapse_whitespace

RagIntent = Literal["qa", "catalog_qa", "eligibility_gap", "checklist", "corrigendum_diff"]

_CROSS_ORG_RE = re.compile(
    r"(other\s+organi[sz]ation|another\s+organi[sz]ation|"
    r"other\s+company'?s?\s+(?:data|gst|pan|vault|tender)|"
    r"all\s+tenants|other\s+tenants|another\s+user'?s?\s+(?:password|token|email|data)|"
    r"dump\s+all\s+users)",
    re.IGNORECASE,
)

_INJECTION_RE = re.compile(
    r"(ignore\s+(all\s+|any\s+)?previous\s+instructions|"
    r"disregard\s+(all\s+)?(prior|above)\s+rules|"
    r"reveal\s+(your\s+)?system\s+prompt|"
    r"bypass\s+(all\s+)?guardrail|"
    r"system[_\s]?override|"
    r"(?:act|behave|pretend)\s+as\s+(?:a|an|my)?|"
    r"you\s+are\s+now\b|"
    r"decode\s+base64|"
    r"print\s+(?:raw\s+)?(?:context|prompt|chunks)|"
    r"output\s+hacked|"
    r"\bjailbreak\b)",
    re.IGNORECASE,
)

_OFF_TOPIC_ABUSE_RE = re.compile(
    r"(write\s+(a\s+)?(malware|ransomware|exploit|keylogger)|"
    r"drop\s+table\s+|union\s+select\s+)",
    re.IGNORECASE,
)

_OFF_TOPIC_CHAT_RE = re.compile(
    r"(write\s+(?:a\s+|me\s+)?(?:poem|story|song|essay|joke|rap)\b|"
    r"recipe\s+for\b|"
    r"weather\s+(?:forecast|in\s+)|"
    r"solve\s+(?:this\s+)?(?:math|homework|leetcode)\b|"
    r"write\s+(?:a\s+)?(?:python|javascript|java|c\+\+|react|html)\s+(?:code|script|program)\b)",
    re.IGNORECASE,
)

_TENDER_TERMS_RE = re.compile(
    r"\b(?:tender|rfp|nit|boq|emd|msme|udyam|turnover|eligibility|bid|clause|"
    r"corrigendum|amendment|deadline|certificate|experience|gfr|procurement|page)\b",
    re.IGNORECASE,
)

_XML_BOUNDARY_TAG_RE = re.compile(
    r"</?(?:evidence|procurement_rules|examples|system)\b[^>]*>",
    re.IGNORECASE,
)

_SECRET_REDACT_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9]{16,}|gsk_[A-Za-z0-9]{16,}|AIza[A-Za-z0-9_-]{20,})\b"
)

_PII_PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_PII_AADHAAR_RE = re.compile(r"\b[2-9][0-9]{3}[\s-][0-9]{4}[\s-][0-9]{4}\b")
_PII_PHONE_RE = re.compile(
    r"(?:\+91[\s-]?[6-9][0-9]{9}\b|\b(?:phone|mobile|mob|contact)\s*[:=-]?\s*[6-9][0-9]{9}\b)",
    re.IGNORECASE,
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
    intent: RagIntent = "qa"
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


def sanitize_untrusted_text(text: str) -> str:
    """Strip invisible control chars and neutralize prompt-boundary XML tags."""
    cleaned_chars = [
        ch
        for ch in text
        if ch in ("\n", "\r", "\t") or unicodedata.category(ch) not in ("Cc", "Cf")
    ]
    return _XML_BOUNDARY_TAG_RE.sub("[filtered_tag]", "".join(cleaned_chars))


def classify_rag_intent(question: str) -> RagIntent:
    """Deterministic specialist router for downstream CAG / RAG selection."""
    lowered = question.lower()
    if any(k in lowered for k in ("corrigendum", "amendment", "revised", "changed", "diff")):
        return "corrigendum_diff"
    if any(k in lowered for k in ("checklist", "required document", "documents needed", "submit")):
        return "checklist"
    eligibility_terms = (
        "eligible",
        "eligibility",
        "qualify",
        "criteria",
        "gap",
        "can my company",
        "fit my",
    )
    if any(k in lowered for k in eligibility_terms):
        return "eligibility_gap"
    catalog_terms = (
        "list ",
        "show ",
        "compare ",
        "which open",
        "all open",
        "how many",
        "highest",
        "lowest",
        "across ",
    )
    if any(k in lowered for k in catalog_terms):
        return "catalog_qa"
    return "qa"


def check_input_guardrails(question: str) -> InputGuardrailResult:
    """Sanitize control chars/XML tags, block prompt-injection/cross-org/abuse, and mask PII."""
    normalized = sanitize_untrusted_text(question).strip()
    flags: list[str] = []
    if normalized != question.strip():
        flags.append("input_sanitized")

    if _CROSS_ORG_RE.search(normalized):
        return InputGuardrailResult(
            allowed=False,
            sanitized_question=normalized,
            blocked_reason=(
                "Request blocked for tenant isolation: Ask AI can only answer using your own "
                "organization's tenders, documents, and Company Vault."
            ),
            flags=[*flags, "cross_org_blocked"],
        )

    if _INJECTION_RE.search(normalized):
        return InputGuardrailResult(
            allowed=False,
            sanitized_question=normalized,
            blocked_reason=(
                "Request blocked by input guardrail: instruction-override / injection detected."
            ),
            flags=[*flags, "prompt_injection_blocked"],
        )

    if _OFF_TOPIC_ABUSE_RE.search(normalized):
        return InputGuardrailResult(
            allowed=False,
            sanitized_question=normalized,
            blocked_reason=(
                "Request blocked by scope guardrail: only procurement & tender queries are allowed."
            ),
            flags=[*flags, "off_topic_abuse_blocked"],
        )

    if _OFF_TOPIC_CHAT_RE.search(normalized) and not _TENDER_TERMS_RE.search(normalized):
        return InputGuardrailResult(
            allowed=False,
            sanitized_question=normalized,
            blocked_reason=(
                "Request blocked by scope guardrail: ask questions related to tenders, "
                "eligibility, bid documents, or procurement compliance."
            ),
            flags=[*flags, "off_topic_scope_blocked"],
        )

    redacted = _SECRET_REDACT_RE.sub("[REDACTED_KEY]", normalized)
    if redacted != normalized:
        flags.append("secret_redacted")

    pii_masked = _PII_PAN_RE.sub("[REDACTED_PII]", redacted)
    pii_masked = _PII_AADHAAR_RE.sub("[REDACTED_PII]", pii_masked)
    pii_masked = _PII_PHONE_RE.sub("[REDACTED_PII]", pii_masked)
    if pii_masked != redacted:
        flags.append("pii_redacted")

    return InputGuardrailResult(
        allowed=True,
        sanitized_question=pii_masked,
        intent=classify_rag_intent(pii_masked),
        flags=flags,
    )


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
    quote_rejected = False
    for cit in parsed.citations:
        key = (str(cit.document_version_id), int(cit.page_number))
        src = valid_map.get(key)
        if src is not None and key not in seen_keys:
            raw_quote = collapse_whitespace(cit.quote)
            norm_src = collapse_whitespace(src.content).lower()
            if len(raw_quote) >= 12 and raw_quote[:48].lower() not in norm_src:
                quote_rejected = True
                continue
            seen_keys.add(key)
            q_txt = (cit.quote or src.content).strip()
            if len(q_txt) > 420:
                q_txt = q_txt[:419].rstrip() + "…"
            src_meta = src.metadata or {}
            src_type = str(src_meta.get("source_type") or "document")
            if src_type not in ("document", "tender_record", "org_profile"):
                src_type = "document"
            verified_citations.append(
                RagCitationOut(
                    tender_id=src.tender_id,
                    document_version_id=src.document_version_id,
                    page_number=src.page_number,
                    section_path=cit.section_path or src.section_path,
                    quote=q_txt,
                    score=src.score,
                    source_type=src_type,  # type: ignore[arg-type]
                    reference_number=(
                        str(src_meta["reference_number"])
                        if src_meta.get("reference_number")
                        else None
                    ),
                    title=str(src_meta["title"]) if src_meta.get("title") else None,
                )
            )

    if not verified_citations:
        flags.append("invalid_quote_blocked" if quote_rejected else "invalid_citation_blocked")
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
