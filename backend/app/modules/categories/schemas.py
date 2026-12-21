from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class CategoryMasterOut(BaseModel):
    id: UUID
    slug: str
    display_name: str
    description: str | None = None
    keywords: list[str] = Field(default_factory=list)
    is_active: bool = True
    sort_order: int = 100
    created_at: datetime
    updated_at: datetime


class CategoryMasterUpsert(BaseModel):
    slug: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    display_name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    keywords: list[str] = Field(default_factory=list)
    is_active: bool = True
    sort_order: int = Field(default=100, ge=0, le=10000)
