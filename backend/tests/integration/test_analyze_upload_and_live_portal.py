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
    public_dns_resolver,
)


def _make_rfp_pdf() -> bytes:
    pdf = pymupdf.open()  # type: ignore[no-untyped-call]
    pages_text = [
        (
            "Office of the Public Works Department Maharashtra\n"
            "NIT No: PWD-MH-2026-SOLAR-501\n"
            "Subject: Supply and Installation of Solar Rooftop Microgrid Plants in Pune\n"
            "Estimated Cost: Rs. 25,00,000. Last Date: 25-12-2026.\n"
        ),
        (
            "Financial & Eligibility Criteria: Earnest Money Deposit (EMD) Rs. 50,000. "
            "MSME / Udyam registered micro enterprises are exempted from EMD payment. "
            "Bidders must submit CA-certified annual turnover of Rs. 15,00,000, GST Registration "
            "Certificate, PAN card, and past similar work orders."
        ),
        (
            "Penalty & Legal Conditions: Delay beyond completion schedule attracts liquidated "
            "damages penalty of 0.5% per week. Submit Non-Blacklisting Undertaking."
        ),
    ]
    for txt in pages_text:
        page = pdf.new_page()
        page.insert_textbox(pymupdf.Rect(72, 72, 520, 760), txt)
    raw = pdf.tobytes()
    pdf.close()
    return bytes(raw)


def test_analyze_upload_live_portal_feed_and_budget_brackets(tmp_path: Path) -> None:
    settings = Settings(
        app_env="test",
        database_url="",
        allow_dev_auth_bypass=False,
        supabase_jwt_secret="analyze-upload-test-jwt-secret-min-32-chars",
        local_storage_dir=str(tmp_path / "storage"),
        pdf_index_batch_size=8,
        llm_provider="extractive",
    )
    app = create_app(settings)
    auth_repo = InMemoryAuthRepository()
    tender_repo = InMemoryTenderRepository()
    ingestion_repo = InMemoryIngestionRepository()
    app.state.auth_repo = auth_repo
    app.state.org_repo = InMemoryOrgRepository(auth_repo)
    app.state.tender_repo = tender_repo
    app.state.ingestion_repo = ingestion_repo
    app.state.reporting_repo = InMemoryReportingRepository(tender_repo, ingestion_repo, auth_repo)
    app.state.category_repo = InMemoryCategoryRepository()
    app.state.document_repo = InMemoryDocumentRepository()
    app.state.bid_repo = InMemoryBidRepository()
    app.state.object_storage = LocalDiskObjectStorage(tmp_path / "storage")
    app.state.embed_fn = lambda texts: [[0.04] * 768 for _ in texts]
    app.state.http_client = SafeHttpClient(resolver=public_dns_resolver)

    with TestClient(app) as client:
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "msme-owner@example.com",
                "password": "StrongPassword123",
                "full_name": "Rohan Kulkarni",
                "organization_name": "Kulkarni Solar Tech",
            },
        )
        assert reg.status_code == 201
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        # Zero-friction PDF upload without tender_id or URL
        pdf_bytes = _make_rfp_pdf()
        analyze_res = client.post(
            "/api/v1/documents/analyze-upload",
            headers=headers,
            files={"file": ("pune_solar_nit.pdf", pdf_bytes, "application/pdf")},
        )
        assert analyze_res.status_code == 201, analyze_res.text
        data = analyze_res.json()

        tender = data["tender"]
        assert tender["portal_slug"] == "uploaded-pdf"
        assert tender["reference_number"] == "PWD-MH-2026-SOLAR-501"
        assert tender["category"] == "electrical-solar"
        assert tender["location_state"] == "Maharashtra"
        assert tender["estimated_value_inr"] == 2_500_000
        assert tender["emd_amount_inr"] == 50_000
        assert tender["is_msme_exempt"] is True
        assert data["pages_parsed"] == 3
        assert data["chunks_indexed"] >= 3
        assert len(data["extracted_requirements"]) >= 3
        assert data["ai_brief"] is not None
        assert any(r["rule_code"] == "GFR-2017-R170" for r in data["compliance_rules"])
        assert data["bid_packet"]["completeness_score"] >= 0

        # Verify GET /tenders/{id}/requirements retrieves clause breakdown
        reqs_res = client.get(f"/api/v1/tenders/{tender['id']}/requirements", headers=headers)
        assert reqs_res.status_code == 200
        assert len(reqs_res.json()["items"]) >= 3

        # Sync live portals without configured URLs returns 0 (no fake seed data)
        sync_res = client.post("/api/v1/tenders/sync-live-portals", headers=headers)
        assert sync_res.status_code == 200
        sync_body = sync_res.json()
        assert sync_body["feed_count"] == 0
        assert sync_body["created"] == 0
        assert sync_body["updated"] == 0

        # Idempotent second sync stays at 0
        sync_res2 = client.post("/api/v1/tenders/sync-live-portals", headers=headers)
        assert sync_res2.status_code == 200
        assert sync_res2.json()["created"] == 0

        # Summary includes budget brackets for Analytics view (real uploaded tender only)
        sum_res = client.get("/api/v1/tenders/summary", headers=headers)
        assert sum_res.status_code == 200
        summary = sum_res.json()
        assert summary["total_tenders"] == 1
        assert len(summary["by_budget_bracket"]) >= 1
