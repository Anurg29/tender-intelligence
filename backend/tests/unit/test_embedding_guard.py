import pytest

from app.infrastructure.ai.embeddings import EmbeddingError
from app.modules.documents.indexer import _flush_chunk_batch


def test_indexing_refuses_placeholder_vectors() -> None:
    with pytest.raises(EmbeddingError):
        _flush_chunk_batch(
            organization_id=None,  # type: ignore[arg-type]
            tender_id=None,  # type: ignore[arg-type]
            version_id=None,  # type: ignore[arg-type]
            pending_chunks=[{"content": "Tender evidence"}],
            doc_repo=None,  # type: ignore[arg-type]
            embed_fn=lambda texts: [[0.0] * 768 for _ in texts],
        )
