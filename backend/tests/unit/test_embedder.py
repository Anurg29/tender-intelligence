import math

import httpx
import pytest
import respx

from app.core.config import Settings
from app.infrastructure.ai import embeddings as embedder
from app.infrastructure.ai.embeddings import (
    EmbeddingError,
    default_passage_embedder,
    default_query_embedder,
    embed_checked,
    gemini_embedder,
    resolve_passage_embedder,
    resolve_query_embedder,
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


@respx.mock
def test_gemini_embedder_batches_normalizes_and_checks_errors() -> None:
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-embedding-001:batchEmbedContents"
    route = respx.post(url).mock(
        return_value=httpx.Response(
            200,
            json={
                "embeddings": [
                    {"values": [2.0] * 768},
                    {"values": [0.5] + [0.0] * 767},
                ]
            },
        )
    )
    fn = gemini_embedder(
        api_key="test-gemini-key",
        model_name="gemini-embedding-001",
        task_type="RETRIEVAL_DOCUMENT",
    )
    vectors = fn(["chunk one", "chunk two"])
    assert len(vectors) == 2
    assert len(vectors[0]) == 768
    assert math.isclose(sum(x * x for x in vectors[0]), 1.0, rel_tol=1e-6)
    assert route.calls[0].request.headers["x-goog-api-key"] == "test-gemini-key"
    assert b'"outputDimensionality":768' in route.calls[0].request.content
    assert b'"taskType":"RETRIEVAL_DOCUMENT"' in route.calls[0].request.content

    respx.post(url).mock(return_value=httpx.Response(429, json={"error": {"message": "quota"}}))
    with pytest.raises(EmbeddingError):
        fn(["rate limited"])


@respx.mock
def test_resolve_embedder_switches_by_provider_and_key(monkeypatch: pytest.MonkeyPatch) -> None:
    import numpy as np

    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-embedding-001:batchEmbedContents"
    respx.post(url).mock(
        return_value=httpx.Response(200, json={"embeddings": [{"values": [1.0] + [0.0] * 767}]})
    )

    # auto + key -> Gemini RETRIEVAL_DOCUMENT / RETRIEVAL_QUERY
    s_gemini = Settings(gemini_api_key="key-123", embedding_provider="auto")
    passage_vecs = resolve_passage_embedder(s_gemini)(["tender clause"])
    query_vecs = resolve_query_embedder(s_gemini)(["turnover requirement?"])
    assert len(passage_vecs[0]) == 768 and len(query_vecs[0]) == 768

    # auto without key -> local SentenceTransformer fallback
    class FakeModel:
        def encode(self, texts: list[str], **_kw: object) -> object:
            return np.ones((len(texts), 768))

    monkeypatch.setattr(embedder, "_load_model", lambda _name: FakeModel())
    s_local = Settings(gemini_api_key="", embedding_provider="auto")
    assert len(resolve_passage_embedder(s_local)(["clause"])[0]) == 768

    # explicit gemini without key fails closed
    with pytest.raises(EmbeddingError):
        resolve_query_embedder(Settings(gemini_api_key="", embedding_provider="gemini"))
