from io import BytesIO

import pymupdf
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.infrastructure.ai.embeddings import EmbeddingError


def _pdf(text: str) -> bytes:
    pdf = pymupdf.open()
    pdf.new_page().insert_text((72, 72), text)
    return bytes(pdf.tobytes())


def _app(client: TestClient) -> FastAPI:
    assert isinstance(client.app, FastAPI)
    return client.app


def _tender(client: TestClient, ref: str = "R-1") -> str:
    res = client.post(
        "/api/v1/tenders",
        json={
            "portal_slug": "p",
            "title": "Road work",
            "reference_number": ref,
            "tender_url": f"https://portal.example.org/{ref}",
        },
    )
    return str(res.json()["id"])


def _upload(client: TestClient, tender_id: str, name: str, body: bytes, **form: str):  # type: ignore[no-untyped-def]
    return client.post(
        "/api/v1/documents/upload",
        data={"tender_id": tender_id, **form},
        files={"file": (name, BytesIO(body), "application/pdf")},
    )


def _searchable(client: TestClient) -> set[str]:
    return {c["content"] for c in _app(client).state.document_repo.chunks if c["is_current"]}


def test_second_document_does_not_hide_the_first(test_client: TestClient) -> None:
    tid = _tender(test_client)
    assert _upload(test_client, tid, "rfp.pdf", _pdf("Main RFP")).status_code == 201
    assert _upload(test_client, tid, "annex.pdf", _pdf("Annexure A")).status_code == 201
    assert _searchable(test_client) == {"Main RFP", "Annexure A"}


def test_revised_document_replaces_old_one_and_old_one_can_return(
    test_client: TestClient,
) -> None:
    tid = _tender(test_client)
    v1, v2 = _pdf("EMD 1 lakh"), _pdf("EMD 2 lakh")
    v1_id = _upload(test_client, tid, "v1.pdf", v1).json()["document"]["id"]
    v2_id = _upload(test_client, tid, "v2.pdf", v2, replaces_document_id=v1_id).json()["document"][
        "id"
    ]
    assert _searchable(test_client) == {"EMD 2 lakh"}

    back = _upload(test_client, tid, "v1.pdf", v1, replaces_document_id=v2_id).json()
    assert back["deduplicated"] is False
    assert _searchable(test_client) == {"EMD 1 lakh"}


def test_already_indexed_upload_still_retires_the_replaced_document(
    test_client: TestClient,
) -> None:
    tid = _tender(test_client)
    old_id = _upload(test_client, tid, "old.pdf", _pdf("Old")).json()["document"]["id"]
    _upload(test_client, tid, "new.pdf", _pdf("New"))
    again = _upload(test_client, tid, "new.pdf", _pdf("New"), replaces_document_id=old_id)
    assert again.status_code == 201
    assert "Old" not in _searchable(test_client)


def test_cannot_replace_document_of_another_tender(test_client: TestClient) -> None:
    first, second = _tender(test_client, "R-1"), _tender(test_client, "R-2")
    doc_id = _upload(test_client, first, "a.pdf", _pdf("A")).json()["document"]["id"]
    res = _upload(test_client, second, "b.pdf", _pdf("B"), replaces_document_id=doc_id)
    assert res.status_code == 404
    assert _searchable(test_client) == {"A"}


def test_embedding_failure_returns_503_and_indexes_nothing(test_client: TestClient) -> None:
    def broken(_texts: list[str]) -> list[list[float]]:
        raise EmbeddingError("model missing")

    _app(test_client).state.embed_fn = broken
    res = _upload(test_client, _tender(test_client), "a.pdf", _pdf("A"))
    assert res.status_code == 503
    assert _searchable(test_client) == set()
