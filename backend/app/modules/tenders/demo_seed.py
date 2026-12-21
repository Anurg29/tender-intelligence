import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from app.infrastructure.ai.embeddings import EmbedFn
from app.modules.alerts.workflow_repository import WorkflowRepositoryProtocol
from app.modules.documents.repository import DocumentRepositoryProtocol
from app.modules.eligibility.rules import canonicalize_url
from app.modules.organizations.repository import OrganizationRepositoryProtocol
from app.modules.tenders.repository import TenderRepositoryProtocol
from app.modules.websites.ingestion_repository import IngestionRepositoryProtocol


def seed_demo_contractor_workspace(
    *,
    organization_id: UUID,
    user_id: UUID,
    org_repo: OrganizationRepositoryProtocol,
    tender_repo: TenderRepositoryProtocol,
    doc_repo: DocumentRepositoryProtocol,
    workflow_repo: WorkflowRepositoryProtocol,
    ingestion_repo: IngestionRepositoryProtocol,
    embed_fn: EmbedFn,
) -> dict[str, int]:
    """Populate Team-Omen demo data (MahaTenders/CPPP notices, V1 vs Corrigendum, certs)."""
    now = datetime.now(UTC)

    org_repo.update_profile(
        organization_id,
        organization_tier="msme",
        business_categories=["civil-construction"],
        preferred_states=["Maharashtra"],
        annual_turnover_inr=6_200_000,
        is_msme_registered=True,
        max_emd_inr=150_000,
        gst_number="27AABCV1234F1Z5",
        pan_number="AABCV1234F",
        udyam_number="UDYAM-MH-01-0042101",
        registered_city="Amravati",
        registered_state="Maharashtra",
        signatory_name="Prakash Deshmukh",
        signatory_designation="Managing Partner",
        past_projects=[
            {
                "title": "Bituminous Road Strengthening - Wardha SH-12",
                "client": "Maharashtra PWD",
                "value_inr": 7_500_000,
                "year": 2024,
            },
            {
                "title": "Municipal Storm Water Drainage Phase-I",
                "client": "Amravati Municipal Corporation",
                "value_inr": 4_200_000,
                "year": 2025,
            },
        ],
    )

    demo_tenders = [
        (
            "mahatenders",
            "DEMO-101",
            "Road resurfacing in Amravati",
            "Municipal Works Department, Amravati",
            "Amravati",
            12_000_000,
            120_000,
            False,
            12,
            "https://mahatenders.gov.in/nicgep/app/demo/DEMO-101",
        ),
        (
            "eprocure-cppp",
            "DEMO-102",
            "Drain repairs in Nagpur",
            "Nagpur Municipal Corporation",
            "Nagpur",
            4_600_000,
            46_000,
            True,
            17,
            "https://eprocure.gov.in/eprocure/app/demo/DEMO-102",
        ),
        (
            "mahatenders",
            "DEMO-103",
            "Footpath works in Akola",
            "Akola Municipal Works Division",
            "Akola",
            3_200_000,
            None,
            True,
            21,
            "https://mahatenders.gov.in/nicgep/app/demo/DEMO-103",
        ),
    ]

    created_tenders = []
    for (
        portal_slug,
        ref,
        title,
        auth_name,
        city,
        est_val,
        emd_val,
        msme_ok,
        days_left,
        url,
    ) in demo_tenders:
        rec, _ = tender_repo.upsert_tender(
            organization_id=organization_id,
            portal_id=None,
            created_by_user_id=user_id,
            portal_slug=portal_slug,
            category="civil-construction",
            location_state="Maharashtra",
            location_city=city,
            estimated_value_inr=est_val,
            emd_amount_inr=emd_val,
            is_msme_exempt=msme_ok,
            title=title,
            issuing_authority=auth_name,
            reference_number=ref,
            tender_url=canonicalize_url(url),
            published_at=now - timedelta(days=5),
            deadline_at=now + timedelta(days=days_left),
            status="open",
            extra_data={"demo": True},
        )
        created_tenders.append(rec)

    primary = created_tenders[0]
    ingestion_repo.log_activity(
        organization_id=organization_id,
        user_id=user_id,
        action="tender.saved",
        entity_type="tender",
        entity_id=primary.id,
        tender_id=primary.id,
    )

    v1_deadline = (now + timedelta(days=10)).isoformat()
    v2_deadline = (now + timedelta(days=12)).isoformat()

    nit_chunks: list[dict[str, Any]] = [
        {
            "page_number": 14,
            "section_path": "Clause 4.2 Financial eligibility",
            "content": (
                "4.2 Financial eligibility: Average annual turnover for FY 2023-24, 2024-25 "
                "and 2025-26 must be at least Rs. 50 lakh."
            ),
            "metadata": {"clause_ref": "Clause 4.2"},
        },
        {
            "page_number": 15,
            "section_path": "Clause 4.3 Technical experience",
            "content": (
                "4.3 Similar projects: Bidder must have executed at least 2 completed civil "
                "road resurfacing works in the last 5 years."
            ),
            "metadata": {"clause_ref": "Clause 4.3"},
        },
        {
            "page_number": 16,
            "section_path": "Clause 4.4 Contractor registration",
            "content": (
                "4.4 Contractor registration: Bidder must submit a valid Class-IV or above "
                "PWD Contractor Registration Certificate and GST/PAN copies."
            ),
            "metadata": {"clause_ref": "Clause 4.4"},
        },
    ]
    nit_sha = hashlib.sha256(b"demo-nit-v1").hexdigest()
    nit_doc, nit_ver_id = doc_repo.create_parsing_version(
        organization_id=organization_id,
        tender_id=primary.id,
        uploaded_by_user_id=user_id,
        filename="NIT.pdf",
        mime_type="application/pdf",
        sha256=nit_sha,
        storage_path="demo/NIT.pdf",
        parser_name="demo-seed",
        page_count=18,
        document_category="notice",
        extracted_tender_summary={
            "title": primary.title,
            "deadline_at": v1_deadline,
            "estimated_value_inr": 12_000_000,
            "emd_amount_inr": 120_000,
            "min_turnover_inr": 5_000_000,
            "is_msme_exempt": False,
        },
    )
    nit_vecs = embed_fn([str(c["content"]) for c in nit_chunks])
    doc_repo.append_chunk_batch(
        organization_id=organization_id,
        tender_id=primary.id,
        document_version_id=nit_ver_id,
        chunks=nit_chunks,
        embeddings=nit_vecs,
    )
    doc_repo.activate_version(
        organization_id=organization_id,
        tender_id=primary.id,
        document_id=nit_doc.id,
        version_id=nit_ver_id,
        page_count=18,
    )

    corr_chunks: list[dict[str, Any]] = [
        {
            "page_number": 1,
            "section_path": "Corrigendum 01 - Revised Criteria",
            "content": (
                "Corrigendum 01: Closing date extended by 2 days. Minimum average annual "
                "turnover revised from Rs. 50 lakh to Rs. 70 lakh."
            ),
            "metadata": {"clause_ref": "Corrigendum 01"},
        }
    ]
    corr_sha = hashlib.sha256(b"demo-corrigendum-01").hexdigest()
    corr_doc, corr_ver_id = doc_repo.create_parsing_version(
        organization_id=organization_id,
        tender_id=primary.id,
        uploaded_by_user_id=user_id,
        filename="Corrigendum_01.pdf",
        mime_type="application/pdf",
        sha256=corr_sha,
        storage_path="demo/Corrigendum_01.pdf",
        parser_name="demo-seed",
        page_count=2,
        document_category="corrigendum",
        extracted_tender_summary={
            "title": primary.title,
            "deadline_at": v2_deadline,
            "estimated_value_inr": 12_000_000,
            "emd_amount_inr": 120_000,
            "min_turnover_inr": 7_000_000,
            "is_msme_exempt": False,
        },
    )
    corr_vecs = embed_fn([str(c["content"]) for c in corr_chunks])
    doc_repo.append_chunk_batch(
        organization_id=organization_id,
        tender_id=primary.id,
        document_version_id=corr_ver_id,
        chunks=corr_chunks,
        embeddings=corr_vecs,
    )
    doc_repo.activate_version(
        organization_id=organization_id,
        tender_id=primary.id,
        document_id=corr_doc.id,
        version_id=corr_ver_id,
        page_count=2,
    )

    workflow_repo.upsert_decision(
        organization_id=organization_id,
        tender_id=primary.id,
        decided_by_user_id=user_id,
        bid_decision="hold",
        decision_reason=(
            "Awaiting PWD contractor registration certificate and revised turnover review."
        ),
        portal_deadline_verified=False,
        reviewed_document_version_id=nit_ver_id,
    )
    workflow_repo.mark_tender_recheck_required(organization_id, primary.id)

    workflow_repo.create_certificate(
        organization_id=organization_id,
        uploaded_by_user_id=user_id,
        certificate_type="turnover_cert",
        certificate_title="CA Certified 3-Year Turnover Statement",
        file_name="CA_Turnover_FY24_26.pdf",
        file_type="application/pdf",
        file_checksum=hashlib.sha256(b"demo-turnover-cert").hexdigest(),
        file_path="demo/certificates/CA_Turnover_FY24_26.pdf",
        verification_status="verified",
    )
    workflow_repo.create_certificate(
        organization_id=organization_id,
        uploaded_by_user_id=user_id,
        certificate_type="work_order",
        certificate_title="PWD & AMC Completed Work Orders",
        file_name="Completed_Work_Orders_Bundle.pdf",
        file_type="application/pdf",
        file_checksum=hashlib.sha256(b"demo-work-orders").hexdigest(),
        file_path="demo/certificates/Completed_Work_Orders_Bundle.pdf",
        verification_status="verified",
    )
    workflow_repo.create_saved_search(
        organization_id=organization_id,
        user_id=user_id,
        search_name="Maharashtra Civil Works (Open)",
        search_filters={"category": "civil-construction", "location_state": "Maharashtra"},
        alerts_enabled=True,
    )
    return {"tenders": len(created_tenders), "documents": 2, "certificates": 2}
