from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class OrganizationOut(BaseModel):
    id: UUID
    name: str
    business_categories: list[str]
    preferred_states: list[str]
    annual_turnover_inr: int | None = None
    is_msme_registered: bool = False
    max_emd_inr: int | None = None
    created_at: datetime
    updated_at: datetime


class OrganizationProfileUpdate(BaseModel):
    """Small-business profile preferences used for MSME tender matching."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    business_categories: list[str] | None = None
    preferred_states: list[str] | None = None
    annual_turnover_inr: int | None = Field(default=None, ge=0)
    is_msme_registered: bool | None = None
    max_emd_inr: int | None = Field(default=None, ge=0)
