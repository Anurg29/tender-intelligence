from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.organizations.schemas import OrganizationTier


class ChecklistItemOut(BaseModel):
    doc_code: str
    doc_name: str
    category: str
    mandatory: bool
    status: str
    citation_page: int | None = None
    evidence_snippet: str | None = None
    action_hint: str


class BidGenerateRequest(BaseModel):
    organization_tier: OrganizationTier | None = None
    custom_notes: str | None = Field(default=None, max_length=2000)


class BidPacketOut(BaseModel):
    id: UUID
    organization_id: UUID
    tender_id: UUID
    created_by_user_id: UUID | None = None
    organization_tier: str
    required_documents: list[ChecklistItemOut] = Field(default_factory=list)
    generated_sections: dict[str, Any] = Field(default_factory=dict)
    completeness_score: int
    status: str
    created_at: datetime
    updated_at: datetime
