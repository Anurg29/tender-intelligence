from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.modules.websites.connectors.base import SafeHttpClient
from app.shared.storage.object_store import LocalDiskObjectStorage
from tests.conftest import (
    InMemoryAuthRepository,
    InMemoryBidRepository,
    InMemoryCategoryRepository,
    InMemoryDocumentRepository,
    InMemoryIngestionRepository,
    InMemoryOrgRepository,
    InMemoryReportingRepository,
    InMemoryTenderRepository,
    InMemoryVectorRepository,
    public_dns_resolver,
)


def _sample_pdf_bytes() -> bytes:
    doc = pymupdf.open()  # type: ignore[no-untyped-call]
    page = doc.new_page()
    page.insert_textbox(
        pymupdf.Rect(72, 72, 520, 760),
        "Clause 3.1 Minimum Average Annual Turnover: Bidders must have an average annual "
        "turnover of INR 50 Lakh in the last 3 financial years. EMD INR 40,000 MSME exempted.",
    )
    raw = bytes(doc.tobytes())
    doc.close()
    return raw


def test_rag_synthesis_eligibility_alerts_and_document_download(tmp_path: Path) -> None:
    settings = Settings(
        app_env="test",
        database_url="",
        allow_dev_auth_bypass=False,
        supabase_jwt_secret="rag-eligibility-test-jwt-secret-min-32-chars",
        local_storage_dir=str(tmp_path / "storage"),
        pdf_index_batch_size=8,
    )
    app = create_app(settings)
    auth_repo = InMemoryAuthRepository()
    tender_repo = InMemoryTenderRepository()
    ingestion_repo = InMemoryIngestionRepository()
    doc_repo = InMemoryDocumentRepository()
    app.state.auth_repo = auth_repo
    app.state.org_repo = InMemoryOrgRepository(auth_repo)
    app.state.tender_repo = tender_repo
    app.state.ingestion_repo = ingestion_repo
    app.state.reporting_repo = InMemoryReportingRepository(tender_repo, ingestion_repo, auth_repo)
    app.state.category_repo = InMemoryCategoryRepository()
    app.state.document_repo = doc_repo
    app.state.bid_repo = InMemoryBidRepository()
    app.state.vector_repo = InMemoryVectorRepository(doc_repo)
    app.state.object_storage = LocalDiskObjectStorage(tmp_path / "storage")
    app.state.embed_fn = lambda texts: [[0.01] * 768 for _ in texts]
    app.state.query_embed_fn = lambda texts: [[0.01] * 768 for _ in texts]
    app.state.http_client = SafeHttpClient(resolver=public_dns_resolver)

    with TestClient(app) as client:
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "parity@example.com",
                "password": "StrongPassword123",
                "full_name": "Kiran Rao",
                "organization_name": "Kiran Infra MSME",
            },
        )
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        client.patch(
            "/api/v1/organizations/me",
            headers=headers,
            json={
                "organization_tier": "msme",
                "business_categories": ["civil-construction"],
                "annual_turnover_inr": 10_000_000,
                "is_msme_registered": True,
                "gst_number": "27AABCK1234Z1Z5",
                "pan_number": "AABCK1234Z",
                "past_projects": [
                    {"title": "Road Upgrade", "client": "PWD", "value_inr": 2_000_000, "year": 2025}
                ],
            },
        )

        deadline = (datetime.now(UTC) + timedelta(days=3)).isoformat()
        tender = client.post(
            "/api/v1/tenders",
            headers=headers,
            json={
                "portal_slug": "mahatenders",
                "category": "civil-construction",
                "title": "Smart Road Resurfacing Phase II",
                "estimated_value_inr": 8_000_000,
                "emd_amount_inr": 40_000,
                "is_msme_exempt": True,
                "deadline_at": deadline,
                "reference_number": "RD-ELIG-22",
                "tender_url": "https://portal.example.org/rd-elig-22",
            },
        ).json()
        tender_id = tender["id"]

        up = client.post(
            "/api/v1/documents/upload",
            headers=headers,
            data={"tender_id": tender_id},
            files={"file": ("rfp.pdf", BytesIO(_sample_pdf_bytes()), "application/pdf")},
        )
        assert up.status_code == 201
        doc_id = up.json()["document"]["id"]

        # Document download returns PDF binary cleanly
        dl = client.get(f"/api/v1/documents/{doc_id}/download", headers=headers)
        assert dl.status_code == 200
        assert dl.content.startswith(b"%PDF")

        # Eligibility check returns 100% score & Eligible status
        elig = client.get(f"/api/v1/tenders/{tender_id}/eligibility", headers=headers)
        assert elig.status_code == 200
        assert elig.json()["eligible"] is True
        assert elig.json()["overall_score"] == 100
        assert any(
            c["code"] == "emd_msme" and c["status"] == "matched" for c in elig.json()["checks"]
        )

        # RAG Q&A returns synthesized extractive answer with verified page citation
        rag = client.post(
            "/api/v1/rag/query",
            headers=headers,
            json={"tender_id": tender_id, "question": "What is the minimum annual turnover?"},
        )
        assert rag.status_code == 200
        assert rag.json()["status"] == "answered"
        assert "50 Lakh" in rag.json()["answer"]
        assert rag.json()["citations"][0]["page_number"] == 1

        # Alerts feed returns both approaching deadline and document upload activity
        alerts = client.get("/api/v1/alerts", headers=headers)
        assert alerts.status_code == 200
        assert alerts.json()["total"] >= 2
        kinds = {item["kind"] for item in alerts.json()["items"]}
        assert "deadline" in kinds
