from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.alerts.schemas import TenderEligibilityOut
from app.modules.alerts.workflow_schemas import DocumentCategory
from app.modules.ask_ai.schemas import ComplianceRuleOut, RagQueryResponse
from app.modules.bid_management.schemas import BidPacketOut
from app.modules.tenders.schemas import TenderOut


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


class FinalizeUploadRequest(BaseModel):
    tender_id: UUID
    object_key: str = Field(min_length=1, max_length=500)
    storage_path: str = Field(min_length=1, max_length=600)
    filename: str = Field(min_length=1, max_length=200)
    sha256: str = Field(min_length=64, max_length=64, pattern=r"^[a-fA-F0-9]{64}$")
    document_category: DocumentCategory = "notice"
    replaces_document_id: UUID | None = None
    idempotency_key: str | None = Field(default=None, max_length=200)


class ProcessingJobOut(BaseModel):
    id: UUID
    organization_id: UUID
    tender_id: UUID | None = None
    document_id: UUID | None = None
    document_version_id: UUID | None = None
    job_type: str
    idempotency_key: str
    job_status: str
    progress_stage: str
    progress_percent: int
    attempt_count: int
    max_attempts: int
    last_error: str | None = None
    created_at: datetime
    updated_at: datetime


class FinalizeUploadOut(BaseModel):
    job: ProcessingJobOut
    deduplicated: bool = False
