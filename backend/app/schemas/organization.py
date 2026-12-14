from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

OrganizationTier = Literal["msme", "partnership", "enterprise"]


class PastProjectItem(BaseModel):
    """Completed project / work order entry for the bid capability resume."""

    title: str = Field(min_length=2, max_length=240)
    client: str = Field(min_length=2, max_length=200)
    value_inr: int | None = Field(default=None, ge=0)
    year: int | None = Field(default=None, ge=1950, le=2100)


class OrganizationOut(BaseModel):
    id: UUID
    name: str
    business_categories: list[str]
    preferred_states: list[str]
    annual_turnover_inr: int | None = None
    is_msme_registered: bool = False
    max_emd_inr: int | None = None
    organization_tier: str = "msme"
    gst_number: str | None = None
    pan_number: str | None = None
    udyam_number: str | None = None
    registered_address: str | None = None
    signatory_name: str | None = None
    signatory_designation: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    certifications: list[str] = Field(default_factory=list)
    past_projects: list[PastProjectItem] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class OrganizationProfileUpdate(BaseModel):
    """Company profile & compliance vault used for matching and Bid Packet generation."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    business_categories: list[str] | None = None
    preferred_states: list[str] | None = None
    annual_turnover_inr: int | None = Field(default=None, ge=0)
    is_msme_registered: bool | None = None
    max_emd_inr: int | None = Field(default=None, ge=0)
    organization_tier: OrganizationTier | None = None
    gst_number: str | None = Field(default=None, max_length=32)
    pan_number: str | None = Field(default=None, max_length=20)
    udyam_number: str | None = Field(default=None, max_length=32)
    registered_address: str | None = Field(default=None, max_length=500)
    signatory_name: str | None = Field(default=None, max_length=120)
    signatory_designation: str | None = Field(default=None, max_length=120)
    contact_email: str | None = Field(default=None, max_length=160)
    contact_phone: str | None = Field(default=None, max_length=32)
    certifications: list[str] | None = None
    past_projects: list[PastProjectItem] | None = None
