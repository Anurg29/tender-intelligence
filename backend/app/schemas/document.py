from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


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
    created_at: datetime


class DocumentUploadResultOut(BaseModel):
    document: DocumentOut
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
