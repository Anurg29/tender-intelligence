from pathlib import Path
from typing import cast
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse, RedirectResponse, Response

from app.api.v1.deps import (
    get_app_settings,
    get_category_repo,
    get_ingestion_repo,
    get_object_storage,
    get_org_repo,
    get_workflow_repo,
)
from app.core.auth import AuthContext, get_auth_context
from app.core.config import Settings
from app.domain.models import CompanyCertificateRecord, OrganizationRecord
from app.modules.alerts.workflow_repository import WorkflowRepositoryProtocol
from app.modules.alerts.workflow_schemas import (
    CertificateStatus,
    CertificateType,
    CompanyCertificateOut,
    CompanyCertificateStatusUpdate,
)
from app.modules.categories.repository import CategoryRepositoryProtocol
from app.modules.documents.indexer import UploadTooLargeError, stream_to_temp_and_hash
from app.modules.organizations.repository import OrganizationRepositoryProtocol
from app.modules.organizations.schemas import (
    OrganizationOut,
    OrganizationProfileUpdate,
    PastProjectItem,
)
from app.modules.websites.ingestion_repository import IngestionRepositoryProtocol
from app.shared.storage.object_store import ObjectStorageProtocol

router = APIRouter(prefix="/organizations", tags=["organizations"])


def _to_org_out(org: OrganizationRecord) -> OrganizationOut:
    return OrganizationOut(
        id=org.id,
        name=org.name,
        business_categories=org.business_categories,
        preferred_states=org.preferred_states,
        annual_turnover_inr=org.annual_turnover_inr,
        is_msme_registered=org.is_msme_registered,
        max_emd_inr=org.max_emd_inr,
        organization_tier=org.organization_tier,
        gst_number=org.gst_number,
        pan_number=org.pan_number,
        udyam_number=org.udyam_number,
        registered_address=org.registered_address,
        signatory_name=org.signatory_name,
        signatory_designation=org.signatory_designation,
        contact_email=org.contact_email,
        contact_phone=org.contact_phone,
        registered_city=org.registered_city,
        registered_state=org.registered_state,
        registered_postal_code=org.registered_postal_code,
        registered_country=org.registered_country,
        website_url=org.website_url,
        organization_size=org.organization_size,
        business_description=org.business_description,
        primary_contact_user_id=org.primary_contact_user_id,
        profile_completed_at=org.profile_completed_at,
        certifications=org.certifications,
        past_projects=[PastProjectItem.model_validate(item) for item in org.past_projects],
        created_at=org.created_at,
        updated_at=org.updated_at,
    )


@router.get("/categories", response_model=list[str])
def list_supported_categories(
    category_repo: CategoryRepositoryProtocol = Depends(get_category_repo),  # noqa: B008
) -> list[str]:
    """Return active tender category slugs stored in category_master."""
    return [c.slug for c in category_repo.list_categories(active_only=True)]


@router.get("/me", response_model=OrganizationOut)
def get_my_organization(
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    org_repo: OrganizationRepositoryProtocol = Depends(get_org_repo),  # noqa: B008
) -> OrganizationOut:
    """Get the authenticated organization's MSME business profile."""
    org = org_repo.get_organization(auth.organization_id)
    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found.",
        )
    return _to_org_out(org)


@router.patch("/me", response_model=OrganizationOut)
def update_my_organization_profile(
    payload: OrganizationProfileUpdate,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    org_repo: OrganizationRepositoryProtocol = Depends(get_org_repo),  # noqa: B008
) -> OrganizationOut:
    """Update business categories, preferred states, and MSME limits for suggestions."""
    try:
        updated = org_repo.update_profile(
            auth.organization_id,
            name=payload.name,
            business_categories=payload.business_categories,
            preferred_states=payload.preferred_states,
            annual_turnover_inr=payload.annual_turnover_inr,
            is_msme_registered=payload.is_msme_registered,
            max_emd_inr=payload.max_emd_inr,
            organization_tier=payload.organization_tier,
            gst_number=payload.gst_number,
            pan_number=payload.pan_number,
            udyam_number=payload.udyam_number,
            registered_address=payload.registered_address,
            signatory_name=payload.signatory_name,
            signatory_designation=payload.signatory_designation,
            contact_email=payload.contact_email,
            contact_phone=payload.contact_phone,
            registered_city=payload.registered_city,
            registered_state=payload.registered_state,
            registered_postal_code=payload.registered_postal_code,
            registered_country=payload.registered_country,
            website_url=payload.website_url,
            organization_size=payload.organization_size,
            business_description=payload.business_description,
            certifications=payload.certifications,
            past_projects=(
                [item.model_dump() for item in payload.past_projects]
                if payload.past_projects is not None
                else None
            ),
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return _to_org_out(updated)


def _to_certificate_out(rec: CompanyCertificateRecord) -> CompanyCertificateOut:
    return CompanyCertificateOut(
        id=rec.id,
        organization_id=rec.organization_id,
        uploaded_by_user_id=rec.uploaded_by_user_id,
        certificate_type=rec.certificate_type,
        certificate_title=rec.certificate_title,
        file_name=rec.file_name,
        file_type=rec.file_type,
        file_checksum=rec.file_checksum,
        file_path=rec.file_path,
        verification_status=cast(CertificateStatus, rec.verification_status),
        review_notes=rec.review_notes,
        expires_at=rec.expires_at,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


@router.get("/me/certificates", response_model=list[CompanyCertificateOut])
def list_company_certificates(
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    workflow_repo: WorkflowRepositoryProtocol = Depends(get_workflow_repo),  # noqa: B008
) -> list[CompanyCertificateOut]:
    """List company compliance certificates stored for eligibility verification."""
    return [_to_certificate_out(c) for c in workflow_repo.list_certificates(auth.organization_id)]


@router.post(
    "/me/certificates",
    response_model=CompanyCertificateOut,
    status_code=status.HTTP_201_CREATED,
)
def upload_company_certificate(
    file: UploadFile = File(...),  # noqa: B008
    certificate_type: CertificateType = Form(...),  # noqa: B008
    certificate_title: str = Form(...),  # noqa: B008
    verification_status: CertificateStatus = Form(default="verified"),  # noqa: B008
    review_notes: str | None = Form(default=None),  # noqa: B008
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    workflow_repo: WorkflowRepositoryProtocol = Depends(get_workflow_repo),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
    storage: ObjectStorageProtocol = Depends(get_object_storage),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
) -> CompanyCertificateOut:
    """Upload a company compliance certificate (GST, PAN, Registration, Turnover, Work Order)."""
    filename = file.filename or "certificate.pdf"
    mime_type = (file.content_type or "application/pdf").lower()
    suffix = Path(filename).suffix or ".pdf"
    tmp_path: Path | None = None
    try:
        tmp_path, sha256, _ = stream_to_temp_and_hash(
            file.file,
            max_bytes=settings.max_pdf_upload_bytes,
            suffix=suffix,
        )
        safe_name = Path(filename).name.replace(" ", "_")
        object_key = (
            f"org/{auth.organization_id}/certificates/{certificate_type}/{sha256[:16]}_{safe_name}"
        )
        storage_path = storage.store_file(
            object_key=object_key,
            file_path=tmp_path,
            content_type=mime_type,
        )
        rec = workflow_repo.create_certificate(
            organization_id=auth.organization_id,
            uploaded_by_user_id=auth.user_id,
            certificate_type=certificate_type,
            certificate_title=certificate_title.strip() or filename,
            file_name=filename,
            file_type=mime_type,
            file_checksum=sha256,
            file_path=storage_path,
            verification_status=verification_status,
            review_notes=review_notes,
        )
        ingestion_repo.log_activity(
            organization_id=auth.organization_id,
            user_id=auth.user_id,
            action="certificate.uploaded",
            entity_type="company_certificate",
            entity_id=rec.id,
            details={
                "certificate_type": certificate_type,
                "file_name": filename,
                "verification_status": verification_status,
            },
        )
        return _to_certificate_out(rec)
    except UploadTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=str(exc),
        ) from exc
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


@router.patch("/me/certificates/{certificate_id}", response_model=CompanyCertificateOut)
def update_company_certificate_status(
    certificate_id: UUID,
    payload: CompanyCertificateStatusUpdate,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    workflow_repo: WorkflowRepositoryProtocol = Depends(get_workflow_repo),  # noqa: B008
) -> CompanyCertificateOut:
    """Update verification status (verified / pending_review / rejected) of a certificate."""
    updated = workflow_repo.update_certificate_status(
        auth.organization_id,
        certificate_id,
        verification_status=payload.verification_status,
        review_notes=payload.review_notes,
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Certificate not found.")
    return _to_certificate_out(updated)


@router.delete("/me/certificates/{certificate_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_company_certificate(
    certificate_id: UUID,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    workflow_repo: WorkflowRepositoryProtocol = Depends(get_workflow_repo),  # noqa: B008
) -> None:
    if not workflow_repo.delete_certificate(auth.organization_id, certificate_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Certificate not found.")


@router.get("/me/certificates/{certificate_id}/download")
def download_company_certificate(
    certificate_id: UUID,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    workflow_repo: WorkflowRepositoryProtocol = Depends(get_workflow_repo),  # noqa: B008
    storage: ObjectStorageProtocol = Depends(get_object_storage),  # noqa: B008
) -> Response:
    cert = workflow_repo.get_certificate(auth.organization_id, certificate_id)
    if not cert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Certificate not found.")
    local_path = storage.resolve_local_file(storage_path=cert.file_path)
    if local_path is not None and local_path.is_file():
        return FileResponse(path=local_path, media_type=cert.file_type, filename=cert.file_name)
    signed = storage.create_signed_download_url(storage_path=cert.file_path)
    if signed:
        return RedirectResponse(url=signed, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Certificate file not found.")
