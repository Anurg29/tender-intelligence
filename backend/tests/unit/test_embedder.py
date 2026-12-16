import pytest

from app.rag import embedder
from app.rag.embedder import (
    EmbeddingError,
    default_passage_embedder,
    default_query_embedder,
    embed_checked,
)


def test_embed_checked_returns_valid_vectors() -> None:
    assert embed_checked(lambda t: [[0.1] * 768 for _ in t], ["a", "b"]) == [[0.1] * 768] * 2


@pytest.mark.parametrize(
    "vectors",
    [[[0.0] * 768], [[float("nan")] * 768], [[0.1] * 384], []],
    ids=["all-zero", "nan", "wrong-dimension", "missing"],
)
def test_embed_checked_rejects_unsearchable_vectors(vectors: list[list[float]]) -> None:
    with pytest.raises(EmbeddingError):
        embed_checked(lambda _t: vectors, ["text"])


def test_embedder_is_lazy_and_adds_passage_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    import numpy as np

    seen: list[str] = []

    class FakeModel:
        def encode(self, texts: list[str], **_kw: object) -> object:
            seen.extend(texts)
            return np.ones((len(texts), 768))

    loads: list[str] = []
    monkeypatch.setattr(embedder, "_load_model", lambda name: loads.append(name) or FakeModel())
    embed = default_passage_embedder("some-model")
    assert loads == []
    assert len(embed(["EMD is 5 lakh"])[0]) == 768
    assert loads == ["some-model"] and seen == ["passage: EMD is 5 lakh"]

    default_query_embedder("some-model")(["what is the EMD?"])
    assert seen[-1] == "query: what is the EMD?"
