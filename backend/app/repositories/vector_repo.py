from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass(slots=True)
class VectorChunkMatch:
    id: UUID
    tender_id: UUID
    document_version_id: UUID | None
    page_number: int
    content: str
    metadata_json: dict[str, Any]
    similarity: float


class SqlAlchemyVectorRepository:
    """PostgreSQL + pgvector cosine similarity query helper (ready for Phase 2 RAG)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def search_similar_chunks(
        self,
        *,
        tenant_id: UUID,
        query_embedding: list[float],
        tender_id: UUID | None = None,
        top_k: int = 10,
    ) -> list[VectorChunkMatch]:
        vec_literal = "[" + ",".join(f"{float(x):.8f}" for x in query_embedding) + "]"
        tender_filter = "AND tender_id = :tender_id" if tender_id is not None else ""
        sql = text(
            f"""
            SELECT
                id,
                tender_id,
                document_version_id,
                page_number,
                content,
                metadata_json,
                (1 - (embedding <=> CAST(:query_vec AS vector)))::float AS similarity
            FROM public.chunks
            WHERE tenant_id = :tenant_id
              {tender_filter}
            ORDER BY embedding <=> CAST(:query_vec AS vector)
            LIMIT :top_k
            """
        )
        params: dict[str, Any] = {
            "tenant_id": tenant_id,
            "query_vec": vec_literal,
            "top_k": top_k,
        }
        if tender_id is not None:
            params["tender_id"] = tender_id

        rows = self._session.execute(sql, params).mappings().all()
        return [
            VectorChunkMatch(
                id=row["id"],
                tender_id=row["tender_id"],
                document_version_id=row["document_version_id"],
                page_number=int(row["page_number"]),
                content=str(row["content"]),
                metadata_json=dict(row["metadata_json"] or {}),
                similarity=float(row["similarity"]),
            )
            for row in rows
        ]
