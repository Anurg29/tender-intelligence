import math
import os
from collections.abc import Callable
from threading import Lock
from typing import Any

EMBEDDING_DIMENSION = 768  # must match document_chunks.embedding vector(768)

EmbedFn = Callable[[list[str]], list[list[float]]]

_MODEL_CACHE: dict[str, Any] = {}
_MODEL_LOCK = Lock()


class EmbeddingError(RuntimeError):
    """Raised when text cannot be embedded; callers must not index the affected chunks."""


def _load_model(model_name: str) -> Any:
    """Load the model once per process; concurrent first requests share one load."""
    with _MODEL_LOCK:
        if model_name not in _MODEL_CACHE:
            os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
            try:
                from sentence_transformers import SentenceTransformer

                _MODEL_CACHE[model_name] = SentenceTransformer(model_name)
            except Exception as exc:
                raise EmbeddingError(
                    f"Embedding model {model_name!r} could not be loaded: {exc}"
                ) from exc
        return _MODEL_CACHE[model_name]


def _build_embedder(model_name: str, prefix: str) -> EmbedFn:
    def _embed(texts: list[str]) -> list[list[float]]:
        model = _load_model(model_name)
        prefixed = [f"{prefix}: {t}" for t in texts]
        vectors = model.encode(prefixed, normalize_embeddings=True, show_progress_bar=False)
        return [vec.tolist() for vec in vectors]

    return _embed


def default_passage_embedder(model_name: str = "intfloat/multilingual-e5-base") -> EmbedFn:
    """Return an E5 embedder for stored text. The model loads on the first call, not here."""
    return _build_embedder(model_name, "passage")


def default_query_embedder(model_name: str = "intfloat/multilingual-e5-base") -> EmbedFn:
    """Return an E5 embedder for search questions, sharing the passage embedder's model."""
    return _build_embedder(model_name, "query")


def embed_checked(embed_fn: EmbedFn, texts: list[str]) -> list[list[float]]:
    """Embed texts, rejecting vectors that could never be found by cosine search."""
    vectors = embed_fn(texts)
    if len(vectors) != len(texts):
        raise EmbeddingError(f"Expected {len(texts)} embeddings, got {len(vectors)}.")
    for vec in vectors:
        if len(vec) != EMBEDDING_DIMENSION:
            raise EmbeddingError(
                f"Expected {EMBEDDING_DIMENSION}-dimension embeddings, got {len(vec)}."
            )
        if not all(math.isfinite(x) for x in vec) or not any(vec):
            raise EmbeddingError("Embedding model returned an all-zero or non-finite vector.")
    return vectors
