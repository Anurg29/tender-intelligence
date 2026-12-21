from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.api.v1.deps import (
    get_bid_repo,
    get_document_repo,
    get_ingestion_repo,
    get_org_repo,
    get_tender_repo,
)
from app.core.auth import AuthContext, get_auth_context
from app.domain.models import BidPacketRecord
from app.modules.bid_management.bid_builder import (
    build_bid_packet_sections,
    extract_required_documents_from_chunks,
)
from app.modules.bid_management.document_export import render_bid_packet_docx, render_bid_packet_pdf
from app.modules.bid_management.repository import BidRepositoryProtocol
from app.modules.bid_management.schemas import BidGenerateRequest, BidPacketOut, ChecklistItemOut
from app.modules.documents.repository import DocumentRepositoryProtocol
from app.modules.organizations.repository import OrganizationRepositoryProtocol
from app.modules.tenders.repository import TenderRepositoryProtocol
from app.modules.websites.ingestion_repository import IngestionRepositoryProtocol

router = APIRouter(prefix="/bids", tags=["bids"])


def _to_bid_out(rec: BidPacketRecord) -> BidPacketOut:
    return BidPacketOut(
        id=rec.id,
        organization_id=rec.organization_id,
        tender_id=rec.tender_id,
        created_by_user_id=rec.created_by_user_id,
        organization_tier=rec.organization_tier,
        required_documents=[ChecklistItemOut(**item) for item in rec.required_documents],
        generated_sections=rec.generated_sections,
        completeness_score=rec.completeness_score,
        status=rec.status,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


@router.post("/{tender_id}/generate", response_model=BidPacketOut, status_code=status.HTTP_200_OK)
def generate_bid_packet(
    tender_id: UUID,
    payload: BidGenerateRequest | None = None,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    org_repo: OrganizationRepositoryProtocol = Depends(get_org_repo),  # noqa: B008
    doc_repo: DocumentRepositoryProtocol = Depends(get_document_repo),  # noqa: B008
    bid_repo: BidRepositoryProtocol = Depends(get_bid_repo),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
) -> BidPacketOut:
    """Extract required tender documents from chunks and assemble resume-style Bid Packet."""
    tender_pair = tender_repo.get_tender_with_portal(auth.organization_id, tender_id)
    if not tender_pair:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")
    tender, _portal = tender_pair

    org = org_repo.get_organization(auth.organization_id)
    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found."
        )

    chunks = doc_repo.list_tender_chunks(auth.organization_id, tender_id)
    req = payload or BidGenerateRequest()
    tier = (req.organization_tier or org.organization_tier or "msme").strip().lower()

    checklist = extract_required_documents_from_chunks(
        tender=tender,
        org=org,
        chunks=chunks,
        tier_override=tier,
    )
    sections, score = build_bid_packet_sections(
        tender=tender,
        org=org,
        required_documents=checklist,
        tier_override=tier,
        custom_notes=req.custom_notes,
    )
    packet_status = "ready" if score == 100 else "draft"
    saved = bid_repo.upsert_bid_packet(
        organization_id=auth.organization_id,
        tender_id=tender_id,
        created_by_user_id=auth.user_id,
        organization_tier=tier,
        required_documents=checklist,
        generated_sections=sections,
        completeness_score=score,
        status=packet_status,
    )
    ingestion_repo.log_activity(
        organization_id=auth.organization_id,
        user_id=auth.user_id,
        action="bid.generated",
        entity_type="bid_packet",
        entity_id=saved.id,
        tender_id=tender_id,
        details={"organization_tier": tier, "completeness_score": score},
    )
    return _to_bid_out(saved)


@router.get("/{tender_id}", response_model=BidPacketOut)
def get_bid_packet(
    tender_id: UUID,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    bid_repo: BidRepositoryProtocol = Depends(get_bid_repo),  # noqa: B008
) -> BidPacketOut:
    """Fetch the saved Bid Packet and required document checklist for a tender."""
    packet = bid_repo.get_bid_packet(auth.organization_id, tender_id)
    if not packet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Bid packet not generated yet."
        )
    return _to_bid_out(packet)


@router.get("/{tender_id}/export")
def export_bid_packet(
    tender_id: UUID,
    format: Literal["pdf", "docx"] = Query(default="pdf"),
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    org_repo: OrganizationRepositoryProtocol = Depends(get_org_repo),  # noqa: B008
    bid_repo: BidRepositoryProtocol = Depends(get_bid_repo),  # noqa: B008
) -> Response:
    """Export the generated Bid Packet as a print-ready PDF or editable Word DOCX."""
    packet = bid_repo.get_bid_packet(auth.organization_id, tender_id)
    if not packet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Bid packet not generated yet."
        )
    tender_pair = tender_repo.get_tender_with_portal(auth.organization_id, tender_id)
    org = org_repo.get_organization(auth.organization_id)
    if not tender_pair or not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Tender or organization not found."
        )
    tender, _ = tender_pair

    if format == "docx":
        raw = render_bid_packet_docx(packet, tender, org)
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        filename = f"bid-packet-{tender.reference_number}.docx"
    else:
        raw = render_bid_packet_pdf(packet, tender, org)
        media_type = "application/pdf"
        filename = f"bid-packet-{tender.reference_number}.pdf"

    return Response(
        content=raw,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
