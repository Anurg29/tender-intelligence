import pytest

from app.rag.embeddings import EmbeddingUnavailableError
from app.workers.pdf_indexer import _flush_chunk_batch


def test_indexing_refuses_placeholder_vectors() -> None:
    with pytest.raises(EmbeddingUnavailableError):
        _flush_chunk_batch(
            organization_id=None,  # type: ignore[arg-type]
            tender_id=None,  # type: ignore[arg-type]
            version_id=None,  # type: ignore[arg-type]
            pending_chunks=[{"content": "Tender evidence"}],
            doc_repo=None,  # type: ignore[arg-type]
            embed_fn=None,
        )
