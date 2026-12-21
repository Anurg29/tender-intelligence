import hashlib
from io import BytesIO
from pathlib import Path

import pymupdf
from docx import Document as DocxDocument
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


def _make_sample_tender_pdf() -> bytes:
    pdf = pymupdf.open()  # type: ignore[no-untyped-call]
    pages_text = [
        (
            "NIT No: PWD-2026-SOLAR-99. Supply and Installation of Solar Rooftop System. "
            "Mandatory documents: GST Registration Certificate and PAN Card copy."
        ),
        (
            "Financial Terms: Earnest Money Deposit (EMD) Rs. 50,000. "
            "Registered MSME / Udyam bidders are exempted from EMD payment. "
            "Submit CA-certified annual turnover statement and past work orders."
        ),
        (
            "Legal & Enterprise Compliance: Board Resolution / Power of Attorney for "
            "authorized signatory and Non-Blacklisting Undertaking required."
        ),
    ]
    for txt in pages_text:
        page = pdf.new_page()
        page.insert_textbox(pymupdf.Rect(72, 72, 520, 760), txt)
    raw = pdf.tobytes()
    pdf.close()
    return bytes(raw)


def test_pdf_storage_upload_rag_checklist_and_bid_packet_exports(tmp_path: Path) -> None:
    settings = Settings(
        app_env="test",
        database_url="",
        allow_dev_auth_bypass=False,
        supabase_jwt_secret="bid-builder-test-jwt-secret-min-32-chars",
        local_storage_dir=str(tmp_path / "storage"),
        pdf_index_batch_size=8,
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
    app.state.embed_fn = lambda texts: [[0.03] * 768 for _ in texts]
    app.state.http_client = SafeHttpClient(resolver=public_dns_resolver)

    with TestClient(app) as client:
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "bidder@example.com",
                "password": "StrongPassword123",
                "full_name": "Asha Patil",
                "organization_name": "Surya MSME Solutions",
            },
        )
        assert reg.status_code == 201
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        # Populate Company Vault (MSME tier + Udyam + Past Work Order)
        prof = client.patch(
            "/api/v1/organizations/me",
            headers=headers,
            json={
                "organization_tier": "msme",
                "business_categories": ["electrical-solar"],
                "preferred_states": ["Maharashtra"],
                "annual_turnover_inr": 12_000_000,
                "is_msme_registered": True,
                "max_emd_inr": 100_000,
                "gst_number": "27AABCS1429B1ZS",
                "pan_number": "AABCS1429B",
                "udyam_number": "UDYAM-MH-01-0001234",
                "registered_address": "MIDC Chinchwad, Pune 411019",
                "signatory_name": "Asha Patil",
                "signatory_designation": "Proprietor",
                "certifications": ["ISO 9001:2015"],
                "past_projects": [
                    {
                        "title": "50 kW Solar Rooftop Installation",
                        "client": "PCMC Municipal School",
                        "value_inr": 2_400_000,
                        "year": 2025,
                    }
                ],
            },
        )
        assert prof.status_code == 200
        assert prof.json()["udyam_number"] == "UDYAM-MH-01-0001234"

        tender = client.post(
            "/api/v1/tenders",
            headers=headers,
            json={
                "portal_slug": "mahatenders",
                "title": "Supply and Installation of Solar Rooftop System",
                "issuing_authority": "PWD Electrical Division Pune",
                "emd_amount_inr": 50_000,
                "is_msme_exempt": True,
                "reference_number": "PWD-2026-SOLAR-99",
                "tender_url": "https://portal.example.org/pwd-solar-99",
            },
        ).json()
        tender_id = tender["id"]

        pdf_bytes = _make_sample_tender_pdf()
        sha_hex = hashlib.sha256(pdf_bytes).hexdigest()

        # Signed upload URL flow for huge (10k-page) PDFs
        signed = client.post(
            "/api/v1/documents/upload-url",
            headers=headers,
            json={
                "tender_id": tender_id,
                "filename": "tender_rfp_10k.pdf",
                "sha256": sha_hex,
            },
        )
        assert signed.status_code == 200
        assert "tender-documents/" in signed.json()["storage_path"]

        # Batched streaming multipart upload & page indexing
        up = client.post(
            "/api/v1/documents/upload",
            headers=headers,
            data={"tender_id": tender_id},
            files={"file": ("tender_rfp.pdf", BytesIO(pdf_bytes), "application/pdf")},
        )
        assert up.status_code == 201
        up_json = up.json()
        assert up_json["pages_parsed"] == 3
        assert up_json["chunks_indexed"] >= 3
        assert up_json["deduplicated"] is False
        assert up_json["document"]["storage_path"].startswith("local://tender-documents/")

        # Re-upload identical PDF is deduplicated via SHA-256
        up_dup = client.post(
            "/api/v1/documents/upload",
            headers=headers,
            data={"tender_id": tender_id},
            files={"file": ("tender_rfp.pdf", BytesIO(pdf_bytes), "application/pdf")},
        )
        assert up_dup.status_code == 201
        assert up_dup.json()["deduplicated"] is True

        # Generate MSME Bid Packet (checklist + resume-style sections)
        gen = client.post(f"/api/v1/bids/{tender_id}/generate", headers=headers)
        assert gen.status_code == 200
        pkt = gen.json()
        assert pkt["organization_tier"] == "msme"
        assert pkt["completeness_score"] == 100
        by_code = {item["doc_code"]: item for item in pkt["required_documents"]}
        assert by_code["emd_bid_security"]["status"] == "exempt_msme"
        assert by_code["emd_bid_security"]["citation_page"] == 2
        assert by_code["gst_certificate"]["status"] == "ready"
        assert by_code["gst_certificate"]["citation_page"] == 1
        assert "UDYAM-MH-01-0001234" in pkt["generated_sections"]["emd_or_exemption_declaration"]

        # Export PDF and verify valid binary PDF via PyMuPDF
        pdf_export = client.get(
            f"/api/v1/bids/{tender_id}/export",
            headers=headers,
            params={"format": "pdf"},
        )
        assert pdf_export.status_code == 200
        assert pdf_export.content.startswith(b"%PDF")
        parsed_export = pymupdf.open(stream=pdf_export.content, filetype="pdf")  # type: ignore[no-untyped-call]
        assert len(parsed_export) >= 1
        parsed_export.close()

        # Export DOCX (Enterprise track override) and verify valid Word DOCX
        gen_ent = client.post(
            f"/api/v1/bids/{tender_id}/generate",
            headers=headers,
            json={"organization_tier": "enterprise"},
        )
        assert gen_ent.status_code == 200
        assert gen_ent.json()["organization_tier"] == "enterprise"
        ent_codes = {item["doc_code"] for item in gen_ent.json()["required_documents"]}
        assert "board_resolution_poa" in ent_codes

        docx_export = client.get(
            f"/api/v1/bids/{tender_id}/export",
            headers=headers,
            params={"format": "docx"},
        )
        assert docx_export.status_code == 200
        word_doc = DocxDocument(BytesIO(docx_export.content))
        full_doc_text = "\n".join(p.text for p in word_doc.paragraphs)
        assert "Surya MSME Solutions" in full_doc_text
        assert "PWD-2026-SOLAR-99" in full_doc_text
