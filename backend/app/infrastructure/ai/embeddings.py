import math
import os
from collections.abc import Callable
from threading import Lock
from typing import TYPE_CHECKING, Any, Literal

import httpx

if TYPE_CHECKING:
    from app.core.config import Settings

EMBEDDING_DIMENSION = 768  # must match document_chunks.embedding vector(768)
_GEMINI_BATCH_SIZE = 100

EmbedFn = Callable[[list[str]], list[list[float]]]

_MODEL_CACHE: dict[str, Any] = {}
_MODEL_LOCK = Lock()


class EmbeddingError(RuntimeError):
    """Raised when text cannot be embedded; callers must not index the affected chunks."""


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if not math.isfinite(norm) or norm == 0.0:
        raise EmbeddingError("Embedding vector has zero or non-finite norm.")
    return [float(x) / norm for x in vec]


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


def gemini_embedder(
    *,
    api_key: str,
    model_name: str = "gemini-embedding-001",
    task_type: Literal["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"] = "RETRIEVAL_DOCUMENT",
    dimension: int = EMBEDDING_DIMENSION,
    batch_size: int = _GEMINI_BATCH_SIZE,
) -> EmbedFn:
    """Return an EmbedFn backed by Google Gemini batchEmbedContents (768-d L2-normalized)."""
    cleaned_key = api_key.strip()
    if not cleaned_key:
        raise EmbeddingError("GEMINI_API_KEY is required for Gemini embeddings.")
    clean_model = model_name.removeprefix("models/").strip() or "gemini-embedding-001"
    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{clean_model}:batchEmbedContents"
    )

    def _embed(texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        all_vectors: list[list[float]] = []
        for start in range(0, len(texts), batch_size):
            batch = texts[start : start + batch_size]
            payload = {
                "requests": [
                    {
                        "model": f"models/{clean_model}",
                        "content": {"parts": [{"text": text}]},
                        "taskType": task_type,
                        "outputDimensionality": dimension,
                    }
                    for text in batch
                ]
            }
            try:
                resp = httpx.post(
                    endpoint,
                    headers={"x-goog-api-key": cleaned_key},
                    json=payload,
                    timeout=30.0,
                )
                resp.raise_for_status()
                body = resp.json()
            except (httpx.HTTPError, ValueError) as exc:
                raise EmbeddingError(f"Gemini embedding request failed: {exc}") from exc

            raw_embeddings = body.get("embeddings")
            if not isinstance(raw_embeddings, list) or len(raw_embeddings) != len(batch):
                raise EmbeddingError(
                    f"Gemini embedding returned unexpected count for batch of {len(batch)}."
                )
            for item in raw_embeddings:
                values = item.get("values") if isinstance(item, dict) else None
                if not isinstance(values, list):
                    raise EmbeddingError("Gemini embedding response missing vector values.")
                all_vectors.append(_l2_normalize([float(v) for v in values]))
        return all_vectors

    return _embed


def resolve_passage_embedder(settings: "Settings") -> EmbedFn:
    """Resolve passage embedder from settings (Gemini when configured in auto/gemini mode)."""
    return _resolve_embedder(settings, role="passage")


def resolve_query_embedder(settings: "Settings") -> EmbedFn:
    """Resolve query embedder from settings (Gemini when configured in auto/gemini mode)."""
    return _resolve_embedder(settings, role="query")


def _resolve_embedder(settings: "Settings", *, role: Literal["passage", "query"]) -> EmbedFn:
    provider = settings.embedding_provider
    gemini_key = settings.gemini_api_key.strip()
    if provider == "gemini" or (provider == "auto" and gemini_key):
        return gemini_embedder(
            api_key=gemini_key,
            model_name=settings.gemini_embedding_model,
            task_type="RETRIEVAL_DOCUMENT" if role == "passage" else "RETRIEVAL_QUERY",
            dimension=settings.embedding_dimension,
        )
    if role == "passage":
        return default_passage_embedder(settings.embedding_model)
    return default_query_embedder(settings.embedding_model)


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
