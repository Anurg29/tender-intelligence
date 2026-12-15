from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class RagQueryRequest(BaseModel):
    tender_id: UUID | None = None
    question: str = Field(min_length=3, max_length=2_000)
    document_version_ids: list[UUID] = Field(default_factory=list, max_length=50)
    max_citations: int = Field(default=5, ge=1, le=10)


class RagCitationOut(BaseModel):
    tender_id: UUID
    document_version_id: UUID | None
    page_number: int
    section_path: str | None
    quote: str
    score: float


class RagQueryResponse(BaseModel):
    status: Literal["answered", "insufficient_evidence"]
    answer: str
    citations: list[RagCitationOut]
