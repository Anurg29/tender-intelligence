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


class TenderEligibilityOut(BaseModel):
    tender_id: UUID
    organization_tier: str
    overall_score: int
    eligible: bool
    summary: str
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
