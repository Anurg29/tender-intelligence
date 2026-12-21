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
    section_path: str | None
    content: str
    metadata: dict[str, Any]
    score: float
    cosine_similarity: float | None = None


class SqlAlchemyVectorRepository:
    """PostgreSQL + pgvector + FTS hybrid similarity search helper."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def search_similar_chunks(
        self,
        *,
        organization_id: UUID,
        query_embedding: list[float],
        tender_id: UUID | None = None,
        top_k: int = 10,
        current_only: bool = True,
    ) -> list[VectorChunkMatch]:
        vec_literal = "[" + ",".join(f"{float(x):.8f}" for x in query_embedding) + "]"
        tender_filter = "AND tender_id = :tender_id" if tender_id is not None else ""
        current_filter = "AND is_current = true" if current_only else ""
        sql = text(
            f"""
            SELECT
                id,
                tender_id,
                document_version_id,
                page_number,
                section_path,
                content,
                metadata,
                (1 - (embedding <=> CAST(:query_vec AS vector)))::float AS score
            FROM public.document_chunks
            WHERE organization_id = :organization_id
              {current_filter}
              {tender_filter}
            ORDER BY embedding <=> CAST(:query_vec AS vector)
            LIMIT :top_k
            """
        )
        params: dict[str, Any] = {
            "organization_id": organization_id,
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
                section_path=row["section_path"],
                content=str(row["content"]),
                metadata=dict(row["metadata"] or {}),
                score=float(row["score"]),
                cosine_similarity=float(row["score"]),
            )
            for row in rows
        ]

    def hybrid_search_rrf(
        self,
        *,
        organization_id: UUID,
        query_text: str,
        query_embedding: list[float],
        tender_id: UUID | None = None,
        dense_k: int = 30,
        fts_k: int = 30,
        final_k: int = 20,
        rrf_k: int = 60,
        current_only: bool = True,
    ) -> list[VectorChunkMatch]:
        """Parallel dense pgvector + PostgreSQL FTS fused via Reciprocal Rank Fusion."""
        vec_literal = "[" + ",".join(f"{float(x):.8f}" for x in query_embedding) + "]"
        tender_filter = "AND tender_id = :tender_id" if tender_id is not None else ""
        current_filter = "AND is_current = true" if current_only else ""
        sql = text(
            f"""
            WITH dense AS (
                SELECT
                    id,
                    ROW_NUMBER() OVER (ORDER BY embedding <=> CAST(:query_vec AS vector)) AS rnk
                FROM public.document_chunks
                WHERE organization_id = :organization_id
                  {current_filter}
                  {tender_filter}
                ORDER BY embedding <=> CAST(:query_vec AS vector)
                LIMIT :dense_k
            ),
            keyword AS (
                SELECT
                    id,
                    ROW_NUMBER() OVER (
                        ORDER BY ts_rank_cd(
                            content_tsv, plainto_tsquery('english', :query_text)
                        ) DESC
                    ) AS rnk
                FROM public.document_chunks
                WHERE organization_id = :organization_id
                  {current_filter}
                  {tender_filter}
                  AND content_tsv @@ plainto_tsquery('english', :query_text)
                LIMIT :fts_k
            ),
            fused AS (
                SELECT
                    COALESCE(d.id, k.id) AS chunk_id,
                    (
                        COALESCE(1.0 / (:rrf_k + d.rnk), 0.0)
                        + COALESCE(1.0 / (:rrf_k + k.rnk), 0.0)
                    )::float AS rrf_score
                FROM dense d
                FULL OUTER JOIN keyword k ON d.id = k.id
            )
            SELECT
                c.id,
                c.tender_id,
                c.document_version_id,
                c.page_number,
                c.section_path,
                c.content,
                c.metadata,
                f.rrf_score AS score,
                (1 - (c.embedding <=> CAST(:query_vec AS vector)))::float AS cosine_similarity
            FROM fused f
            JOIN public.document_chunks c ON c.id = f.chunk_id
            ORDER BY f.rrf_score DESC
            LIMIT :final_k
            """
        )
        params: dict[str, Any] = {
            "organization_id": organization_id,
            "query_text": query_text,
            "query_vec": vec_literal,
            "dense_k": dense_k,
            "fts_k": fts_k,
            "final_k": final_k,
            "rrf_k": rrf_k,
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
                section_path=row["section_path"],
                content=str(row["content"]),
                metadata=dict(row["metadata"] or {}),
                score=float(row["score"]),
                cosine_similarity=float(row["cosine_similarity"]),
            )
            for row in rows
        ]
