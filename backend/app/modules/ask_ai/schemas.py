from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class RagQueryRequest(BaseModel):
    tender_id: UUID | None = None
    category: str | None = Field(default=None, max_length=80)
    issuing_authority: str | None = Field(default=None, max_length=200)
    portal_slug: str | None = Field(default=None, max_length=120)
    include_org_profile: bool = True
    question: str = Field(min_length=3, max_length=2_000)
    document_version_ids: list[UUID] = Field(default_factory=list, max_length=50)
    max_citations: int = Field(default=5, ge=1, le=10)


class RagCitationOut(BaseModel):
    tender_id: UUID
    document_version_id: UUID | None
    page_number: int
    section_path: str | None
    quote: str
    score: float
    source_type: Literal["document", "tender_record", "org_profile"] = "document"
    reference_number: str | None = None
    title: str | None = None


class ComplianceRuleOut(BaseModel):
    rule_code: str
    title: str
    applies: bool = True
    explanation: str


class RagQueryResponse(BaseModel):
    status: Literal["answered", "insufficient_evidence"]
    answer: str
    citations: list[RagCitationOut]
    summary_points: list[str] = Field(default_factory=list)
    compliance_rules: list[ComplianceRuleOut] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    provider_used: str = "extractive"
    retrieval_mode: Literal["cag", "rag", "hybrid"] = "hybrid"
    guardrail_flags: list[str] = Field(default_factory=list)
