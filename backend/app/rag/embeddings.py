"""Embedding adapters that enforce the E5 query/passage contract."""

from collections.abc import Callable
from typing import Any


class EmbeddingUnavailableError(RuntimeError):
    """Raised rather than indexing fake vectors when the model is unavailable."""


def build_e5_embedder(model_name: str, *, prefix: str) -> Callable[[list[str]], list[list[float]]]:
    """Lazily load one E5 model and apply its required text prefix consistently."""
    model: Any | None = None

    def embed(texts: list[str]) -> list[list[float]]:
        nonlocal model
        try:
            if model is None:
                from sentence_transformers import SentenceTransformer

                model = SentenceTransformer(model_name)
            vectors = model.encode(
                [f"{prefix}: {text}" for text in texts],
                normalize_embeddings=True,
                show_progress_bar=False,
            )
        except ImportError as exc:
            raise EmbeddingUnavailableError(
                "sentence-transformers is required; refusing to index placeholder embeddings."
            ) from exc
        return [vector.tolist() for vector in vectors]

    return embed
