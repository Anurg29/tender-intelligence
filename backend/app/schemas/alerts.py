from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class EligibilityCheckOut(BaseModel):
    code: str
    label: str
    status: Literal["matched", "warning", "missing"]
    detail: str
    weight: int
    result_label: Literal["pass", "fail", "unknown", "review"] = "unknown"
    clause_ref: str | None = None
    page_number: int | None = None
    required_value: str | None = None
    company_certificate_summary: str | None = None
    certificate_id: UUID | None = None
    verification_status: str | None = None
    next_action: Literal[
        "view_certificate", "add_certificate", "review_certificate", "complete_profile"
    ] | None = None


class TenderEligibilityOut(BaseModel):
    tender_id: UUID
    organization_tier: str
    overall_score: int
    eligible: bool
    summary: str
    recheck_required: bool = False
    based_on_documents: list[str] = Field(default_factory=list)
    checks: list[EligibilityCheckOut] = Field(default_factory=list)


class AlertItemOut(BaseModel):
    id: str
    kind: Literal["deadline", "sync", "activity"]
    severity: Literal["warning", "info"]
    title: str
    detail: str
    tender_id: UUID | None = None
    created_at: datetime


class AlertsListOut(BaseModel):
    items: list[AlertItemOut] = Field(default_factory=list)
    total: int
