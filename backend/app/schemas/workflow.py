from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

CertificateType = Literal[
    "turnover_cert",
    "work_order",
    "contractor_registration",
    "gst_cert",
    "pan_card",
    "udyam_cert",
    "iso_cert",
    "other",
]
CertificateStatus = Literal["verified", "pending_review", "rejected"]
DocumentCategory = Literal["notice", "corrigendum", "annexure", "boq"]


class TenderBidDecisionRequest(BaseModel):
    bid_decision: Literal["bid", "hold", "no_bid"]
    decision_reason: str = Field(default="", max_length=2000)
    portal_deadline_verified: bool = False


class TenderBidDecisionOut(BaseModel):
    id: UUID
    organization_id: UUID
    tender_id: UUID
    decided_by_user_id: UUID | None = None
    bid_decision: Literal["bid", "hold", "no_bid"]
    decision_reason: str = ""
    portal_deadline_verified: bool = False
    recheck_required: bool = False
    reviewed_document_version_id: UUID | None = None
    created_at: datetime
    updated_at: datetime


class CompanyCertificateOut(BaseModel):
    id: UUID
    organization_id: UUID
    uploaded_by_user_id: UUID | None = None
    certificate_type: str
    certificate_title: str
    file_name: str
    file_type: str
    file_checksum: str
    file_path: str
    verification_status: CertificateStatus
    review_notes: str | None = None
    expires_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class CompanyCertificateStatusUpdate(BaseModel):
    verification_status: CertificateStatus
    review_notes: str | None = Field(default=None, max_length=1000)


class SavedTenderSearchCreate(BaseModel):
    search_name: str = Field(min_length=1, max_length=160)
    search_filters: dict[str, Any] = Field(default_factory=dict)
    alerts_enabled: bool = True


class SavedTenderSearchOut(BaseModel):
    id: UUID
    organization_id: UUID
    user_id: UUID | None = None
    search_name: str
    search_filters: dict[str, Any] = Field(default_factory=dict)
    alerts_enabled: bool = True
    created_at: datetime


class TenderUpdateDiffRowOut(BaseModel):
    field: str
    original_value: str
    updated_value: str
    changed: bool


class TenderVersionSummaryOut(BaseModel):
    version_id: UUID
    document_id: UUID
    filename: str
    version_number: int
    document_category: str
    is_current: bool
    requires_scan_review: bool = False
    scan_confidence_score: float | None = None
    created_at: datetime


class TenderUpdatesOut(BaseModel):
    tender_id: UUID
    recheck_required: bool = False
    out_of_date_banner: str | None = None
    latest_amendment_filename: str | None = None
    diffs: list[TenderUpdateDiffRowOut] = Field(default_factory=list)
    versions: list[TenderVersionSummaryOut] = Field(default_factory=list)


class ActionQueueItemOut(BaseModel):
    id: str
    kind: Literal["changed_deadline", "missing_certificate", "ready_upload", "recheck_decision"]
    severity: Literal["warning", "info"]
    title: str
    detail: str
    tender_id: UUID
    target_tab: Literal[
        "overview", "documents", "requirements", "eligibility", "updates", "checklist"
    ]
    created_at: datetime


class ActionQueueOut(BaseModel):
    items: list[ActionQueueItemOut] = Field(default_factory=list)
    total: int


class DocumentExcerptOut(BaseModel):
    document_id: UUID
    filename: str
    version_number: int
    document_category: str
    page_number: int
    requires_scan_review: bool = False
    scan_confidence_score: float | None = None
    sections: list[str] = Field(default_factory=list)
    page_text: str
