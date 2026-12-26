"""Shared query parameter base schema modeled on ntis-platform BaseQueryParameters."""

from typing import Literal

from pydantic import BaseModel, Field


class BaseQueryParameters(BaseModel):
    """Standard pagination, search, and sort query parameters for list endpoints."""

    page_number: int = Field(default=1, ge=1)
    page_size: int = Field(default=10, ge=1, le=200)
    search_term: str | None = Field(default=None, max_length=200)
    sort_by: str | None = Field(default=None, max_length=80)
    sort_order: Literal["asc", "desc"] = "desc"
