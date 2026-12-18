from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.alerts import TenderEligibilityOut
from app.schemas.bid import BidPacketOut
from app.schemas.rag import ComplianceRuleOut, RagQueryResponse
from app.schemas.tender import TenderOut


class DocumentOut(BaseModel):
    id: UUID
    organization_id: UUID
    tender_id: UUID
    uploaded_by_user_id: UUID | None = None
    filename: str
    mime_type: str
    sha256: str
    storage_path: str
    current_version_id: UUID | None = None
    chunk_count: int = 0
    version_number: int = 1
    document_category: str = "notice"
    scan_confidence_score: float | None = None
    requires_scan_review: bool = False
    created_at: datetime


class DocumentUploadResultOut(BaseModel):
    document: DocumentOut
    pages_parsed: int
    chunks_indexed: int
    deduplicated: bool = False


class ExtractedRequirementOut(BaseModel):
    category: str
    title: str
    detail: str
    page_number: int
    severity: Literal["mandatory", "advisory", "risk"]


class AnalyzeUploadResultOut(BaseModel):
    tender: TenderOut
    document: DocumentOut
    eligibility: TenderEligibilityOut
    bid_packet: BidPacketOut
    extracted_requirements: list[ExtractedRequirementOut] = Field(default_factory=list)
    compliance_rules: list[ComplianceRuleOut] = Field(default_factory=list)
    ai_brief: RagQueryResponse | None = None
    pages_parsed: int
    chunks_indexed: int
    deduplicated: bool = False


class SignedUploadRequest(BaseModel):
    tender_id: UUID
    filename: str = Field(min_length=1, max_length=200)
    sha256: str = Field(min_length=64, max_length=64, pattern=r"^[a-fA-F0-9]{64}$")


class SignedUploadOut(BaseModel):
    bucket: str
    object_key: str
    storage_path: str
    signed_url: str
    token: str
    expires_in: str
