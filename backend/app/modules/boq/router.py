"""BOQ Upload, Extraction Review, Immutable Corrections, Quotation & Export API."""

import hashlib
import logging
import tempfile
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status

from app.api.v1.deps import (
    get_boq_repo,
    get_object_storage,
    get_org_repo,
    get_tender_repo,
)
from app.core.auth import AuthContext, get_auth_context
from app.modules.boq.export import render_boq_xlsx, render_quotation_pdf
from app.modules.boq.parser import parse_boq_file
from app.modules.boq.repository import BoqRepositoryProtocol
from app.modules.boq.schemas import (
    BoqDocumentOut,
    BoqItemOut,
    BoqItemRevisionCreate,
    BoqUploadOut,
    QuotationApprovalCreate,
    QuotationCreate,
    QuotationOut,
    QuotationUpdate,
)
from app.modules.organizations.repository import OrganizationRepositoryProtocol
from app.modules.tenders.repository import TenderRepositoryProtocol
from app.shared.storage.object_store import ObjectStorageProtocol, build_pdf_object_key

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/boq", tags=["boq"])

_ALLOWED_SUFFIXES = {".xlsx", ".xls", ".pdf"}
_MAX_BOQ_BYTES = 50 * 1024 * 1024


@router.post(
    "/tenders/{tender_id}/upload",
    response_model=BoqUploadOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_boq_document(
    tender_id: UUID,
    file: UploadFile = File(...),  # noqa: B008
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    boq_repo: BoqRepositoryProtocol = Depends(get_boq_repo),  # noqa: B008
    storage: ObjectStorageProtocol = Depends(get_object_storage),  # noqa: B008
) -> BoqUploadOut:
    """Upload and parse an XLSX, XLS, or PDF BOQ into immutable boq_items."""
    if tender_repo.get_tender_with_portal(auth.organization_id, tender_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")

    filename = Path(file.filename or "boq.xlsx").name
    suffix = Path(filename).suffix.lower()
    if suffix not in _ALLOWED_SUFFIXES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file format. Upload .xlsx, .xls, or .pdf BOQ files.",
        )

    raw = await file.read(_MAX_BOQ_BYTES + 1)
    if len(raw) > _MAX_BOQ_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="BOQ file exceeds the 50 MB limit.",
        )
    if not raw:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")

    sha256 = hashlib.sha256(raw).hexdigest()
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    tmp_path = Path(tmp.name)
    try:
        tmp.write(raw)
        tmp.flush()
        tmp.close()

        try:
            parsed = parse_boq_file(tmp_path, filename)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Could not parse BOQ file: {exc}",
            ) from exc

        object_key = build_pdf_object_key(
            organization_id=auth.organization_id,
            tender_id=tender_id,
            sha256=sha256,
            filename=filename,
        )
        content_type = file.content_type or "application/octet-stream"
        try:
            storage_path = storage.store_file(
                object_key=object_key,
                file_path=tmp_path,
                content_type=content_type,
            )
        except Exception as exc:
            logger.exception("BOQ storage upload failed for %s: %s", object_key, exc)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"BOQ storage upload failed: {exc}",
            ) from exc
    finally:
        tmp_path.unlink(missing_ok=True)

    doc_out, items = boq_repo.create_boq_document(
        organization_id=auth.organization_id,
        tender_id=tender_id,
        user_id=auth.user_id,
        filename=filename,
        sha256=sha256,
        storage_path=storage_path,
        parsed=parsed,
    )
    return BoqUploadOut(document=doc_out, items=items)


@router.get("/tenders/{tender_id}/documents", response_model=list[BoqDocumentOut])
def list_boq_documents(
    tender_id: UUID,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    boq_repo: BoqRepositoryProtocol = Depends(get_boq_repo),  # noqa: B008
) -> list[BoqDocumentOut]:
    return boq_repo.list_boq_documents(auth.organization_id, tender_id)


@router.get("/tenders/{tender_id}/items", response_model=list[BoqItemOut])
def list_boq_items(
    tender_id: UUID,
    boq_document_id: UUID | None = Query(default=None),
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    boq_repo: BoqRepositoryProtocol = Depends(get_boq_repo),  # noqa: B008
) -> list[BoqItemOut]:
    return boq_repo.list_boq_items(
        auth.organization_id, tender_id, boq_document_id=boq_document_id
    )


@router.post("/tenders/{tender_id}/items/{boq_item_id}/revisions", response_model=BoqItemOut)
def create_boq_item_revision(
    tender_id: UUID,
    boq_item_id: UUID,
    payload: BoqItemRevisionCreate,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    boq_repo: BoqRepositoryProtocol = Depends(get_boq_repo),  # noqa: B008
) -> BoqItemOut:
    """Save a manual correction separately while preserving original extracted values immutable."""
    updated = boq_repo.add_item_revision(
        organization_id=auth.organization_id,
        tender_id=tender_id,
        boq_item_id=boq_item_id,
        user_id=auth.user_id,
        payload=payload,
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="BOQ item not found.")
    return updated


@router.post(
    "/tenders/{tender_id}/quotations",
    response_model=QuotationOut,
    status_code=status.HTTP_201_CREATED,
)
def create_quotation(
    tender_id: UUID,
    payload: QuotationCreate,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    boq_repo: BoqRepositoryProtocol = Depends(get_boq_repo),  # noqa: B008
) -> QuotationOut:
    if tender_repo.get_tender_with_portal(auth.organization_id, tender_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")
    return boq_repo.create_quotation(
        organization_id=auth.organization_id,
        tender_id=tender_id,
        user_id=auth.user_id,
        payload=payload,
    )


@router.get("/tenders/{tender_id}/quotations", response_model=list[QuotationOut])
def list_quotations(
    tender_id: UUID,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    boq_repo: BoqRepositoryProtocol = Depends(get_boq_repo),  # noqa: B008
) -> list[QuotationOut]:
    return boq_repo.list_quotations(auth.organization_id, tender_id)


@router.get("/quotations/{quotation_id}", response_model=QuotationOut)
def get_quotation(
    quotation_id: UUID,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    boq_repo: BoqRepositoryProtocol = Depends(get_boq_repo),  # noqa: B008
) -> QuotationOut:
    q = boq_repo.get_quotation(auth.organization_id, quotation_id)
    if q is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")
    return q


@router.patch("/quotations/{quotation_id}", response_model=QuotationOut)
def update_quotation(
    quotation_id: UUID,
    payload: QuotationUpdate,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    boq_repo: BoqRepositoryProtocol = Depends(get_boq_repo),  # noqa: B008
) -> QuotationOut:
    q = boq_repo.update_quotation(
        organization_id=auth.organization_id,
        quotation_id=quotation_id,
        user_id=auth.user_id,
        payload=payload,
    )
    if q is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")
    return q


@router.post("/quotations/{quotation_id}/approvals", response_model=QuotationOut)
def approve_quotation(
    quotation_id: UUID,
    payload: QuotationApprovalCreate,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    boq_repo: BoqRepositoryProtocol = Depends(get_boq_repo),  # noqa: B008
) -> QuotationOut:
    q = boq_repo.record_approval(
        organization_id=auth.organization_id,
        quotation_id=quotation_id,
        user_id=auth.user_id,
        payload=payload,
    )
    if q is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")
    return q


@router.get("/quotations/{quotation_id}/export")
def export_quotation(
    quotation_id: UUID,
    format: Literal["xlsx", "pdf"] = Query(default="xlsx"),
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    boq_repo: BoqRepositoryProtocol = Depends(get_boq_repo),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    org_repo: OrganizationRepositoryProtocol = Depends(get_org_repo),  # noqa: B008
) -> Response:
    """Export Financial Bid strictly separately from the technical bid dossier."""
    q = boq_repo.get_quotation(auth.organization_id, quotation_id)
    if q is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")
    tender_result = tender_repo.get_tender_with_portal(auth.organization_id, q.tender_id)
    org = org_repo.get_organization(auth.organization_id)
    if tender_result is None or org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender or org missing.")
    tender, _portal = tender_result

    safe_ref = tender.reference_number.replace("/", "_")
    if format == "xlsx":
        data = render_boq_xlsx(quotation=q, tender=tender, org=org)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f'attachment; filename="financial-bid-{safe_ref}-v{q.current_version}.xlsx"'
            },
        )
    data = render_quotation_pdf(quotation=q, tender=tender, org=org)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="financial-bid-{safe_ref}-v{q.current_version}.pdf"'
        },
    )
