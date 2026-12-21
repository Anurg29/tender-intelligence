from collections.abc import Callable
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse, RedirectResponse, Response

from app.api.v1.deps import (
    get_app_settings,
    get_bid_repo,
    get_document_repo,
    get_embed_fn,
    get_ingestion_repo,
    get_job_repo,
    get_object_storage,
    get_ocr_fn,
    get_optional_category_repo,
    get_optional_workflow_repo,
    get_org_repo,
    get_tender_repo,
)
from app.api.v1.helpers import build_eligibility_out, to_tender_out
from app.core.auth import AuthContext, get_auth_context
from app.core.config import Settings
from app.core.rate_limit import rate_limit
from app.domain.models import DocumentRecord, ProcessingJobRecord
from app.infrastructure.ai.embeddings import EmbedFn
from app.infrastructure.queue.job_repository import JobRepositoryProtocol
from app.modules.alerts.workflow_repository import WorkflowRepositoryProtocol
from app.modules.alerts.workflow_schemas import DocumentCategory, DocumentExcerptOut
from app.modules.ask_ai.llm_gateway import LlmProviderProtocol, select_llm_provider
from app.modules.ask_ai.orchestrator import run_rag_agent
from app.modules.ask_ai.policy_rules import match_applicable_rules
from app.modules.ask_ai.schemas import ComplianceRuleOut
from app.modules.ask_ai.vector_repository import VectorChunkMatch
from app.modules.bid_management.bid_builder import (
    build_bid_packet_sections,
    extract_required_documents_from_chunks,
)
from app.modules.bid_management.repository import BidRepositoryProtocol
from app.modules.bid_management.schemas import BidPacketOut, ChecklistItemOut
from app.modules.categories.repository import CategoryRepositoryProtocol
from app.modules.documents.indexer import (
    InvalidPdfError,
    NoExtractableTextError,
    UploadTooLargeError,
    index_pdf_file_batched,
    stream_to_temp_and_hash,
)
from app.modules.documents.parser import extract_tender_metadata_from_pdf
from app.modules.documents.repository import DocumentRepositoryProtocol
from app.modules.documents.schemas import (
    AnalyzeUploadResultOut,
    DocumentOut,
    DocumentUploadResultOut,
    ExtractedRequirementOut,
    FinalizeUploadOut,
    FinalizeUploadRequest,
    ProcessingJobOut,
    SignedUploadOut,
    SignedUploadRequest,
)
from app.modules.organizations.repository import OrganizationRepositoryProtocol
from app.modules.tenders.repository import TenderRepositoryProtocol
from app.modules.websites.ingestion_repository import IngestionRepositoryProtocol
from app.shared.storage.object_store import ObjectStorageProtocol, build_pdf_object_key

router = APIRouter(prefix="/documents", tags=["documents"])


def _to_doc_out(rec: DocumentRecord) -> DocumentOut:
    return DocumentOut(
        id=rec.id,
        organization_id=rec.organization_id,
        tender_id=rec.tender_id,
        uploaded_by_user_id=rec.uploaded_by_user_id,
        filename=rec.filename,
        mime_type=rec.mime_type,
        sha256=rec.sha256,
        storage_path=rec.storage_path,
        current_version_id=rec.current_version_id,
        chunk_count=rec.chunk_count,
        version_number=rec.version_number,
        document_category=rec.document_category,
        scan_confidence_score=rec.scan_confidence_score,
        requires_scan_review=rec.requires_scan_review,
        created_at=rec.created_at,
    )


@router.get("", response_model=list[DocumentOut])
def list_tender_documents(
    tender_id: UUID | None = Query(default=None),  # noqa: B008
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    doc_repo: DocumentRepositoryProtocol = Depends(get_document_repo),  # noqa: B008
) -> list[DocumentOut]:
    """List uploaded or crawled tender documents and their Object Storage paths."""
    return [
        _to_doc_out(doc)
        for doc in doc_repo.list_documents(auth.organization_id, tender_id=tender_id)
    ]


def _to_job_out(rec: ProcessingJobRecord) -> ProcessingJobOut:
    return ProcessingJobOut(
        id=rec.id,
        organization_id=rec.organization_id,
        tender_id=rec.tender_id,
        document_id=rec.document_id,
        document_version_id=rec.document_version_id,
        job_type=rec.job_type,
        idempotency_key=rec.idempotency_key,
        job_status=rec.job_status,
        progress_stage=rec.progress_stage,
        progress_percent=rec.progress_percent,
        attempt_count=rec.attempt_count,
        max_attempts=rec.max_attempts,
        last_error=rec.last_error,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


@router.post("/upload-url", response_model=SignedUploadOut)
def request_signed_pdf_upload_url(
    payload: SignedUploadRequest,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    storage: ObjectStorageProtocol = Depends(get_object_storage),  # noqa: B008
) -> SignedUploadOut:
    """Issue a direct Supabase Storage signed upload URL for very large (10k-page) PDFs."""
    if not tender_repo.get_tender_with_portal(auth.organization_id, payload.tender_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")

    object_key = build_pdf_object_key(
        organization_id=auth.organization_id,
        tender_id=payload.tender_id,
        sha256=payload.sha256.lower(),
        filename=payload.filename,
    )
    info = storage.create_signed_upload_url(object_key=object_key)
    return SignedUploadOut(**info)


@router.post(
    "/finalize",
    response_model=FinalizeUploadOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def finalize_signed_pdf_upload(
    payload: FinalizeUploadRequest,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    doc_repo: DocumentRepositoryProtocol = Depends(get_document_repo),  # noqa: B008
    job_repo: JobRepositoryProtocol = Depends(get_job_repo),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
) -> FinalizeUploadOut:
    """Verify org-scoped uploaded object metadata and enqueue an async `pdf_index` job."""
    if not tender_repo.get_tender_with_portal(auth.organization_id, payload.tender_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")

    expected_prefix = f"{auth.organization_id}/{payload.tender_id}/"
    if not payload.object_key.startswith(expected_prefix) or ".." in payload.object_key:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="object_key does not belong to the authenticated organization and tender.",
        )

    if payload.replaces_document_id is not None and not any(
        doc.id == payload.replaces_document_id
        for doc in doc_repo.list_documents(auth.organization_id, tender_id=payload.tender_id)
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="replaces_document_id was not found on this tender.",
        )

    sha = payload.sha256.lower()
    replaces_token = str(payload.replaces_document_id) if payload.replaces_document_id else "new"
    idem_key = (
        payload.idempotency_key.strip()
        if payload.idempotency_key and payload.idempotency_key.strip()
        else (
            f"pdf_index:{auth.organization_id}:{payload.tender_id}:{sha}:"
            f"{replaces_token}:{payload.document_category}"
        )
    )
    job, created = job_repo.enqueue_job(
        organization_id=auth.organization_id,
        tender_id=payload.tender_id,
        idempotency_key=idem_key,
        job_type="pdf_index",
        payload={
            "object_key": payload.object_key,
            "storage_path": payload.storage_path,
            "filename": payload.filename,
            "sha256": sha,
            "document_category": payload.document_category,
            "replaces_document_id": (
                str(payload.replaces_document_id) if payload.replaces_document_id else None
            ),
        },
    )
    if created:
        ingestion_repo.log_activity(
            organization_id=auth.organization_id,
            user_id=auth.user_id,
            action="document.finalize_queued",
            entity_type="processing_job",
            entity_id=job.id,
            tender_id=payload.tender_id,
            details={
                "filename": payload.filename,
                "storage_path": payload.storage_path,
                "document_category": payload.document_category,
            },
        )
    return FinalizeUploadOut(job=_to_job_out(job), deduplicated=not created)


@router.get("/jobs/{job_id}", response_model=ProcessingJobOut)
def get_document_processing_job(
    job_id: UUID,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    job_repo: JobRepositoryProtocol = Depends(get_job_repo),  # noqa: B008
) -> ProcessingJobOut:
    """Return status and progress stage for an async document-processing job."""
    job = job_repo.get_job(auth.organization_id, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return _to_job_out(job)


@router.post(
    "/upload",
    response_model=DocumentUploadResultOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("documents_upload", capacity=4, refill_per_minute=8))],
)
def upload_and_index_pdf(
    tender_id: UUID = Form(...),  # noqa: B008
    file: UploadFile = File(...),  # noqa: B008
    replaces_document_id: UUID | None = Form(default=None),  # noqa: B008
    document_category: DocumentCategory = Form(default="notice"),  # noqa: B008
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    doc_repo: DocumentRepositoryProtocol = Depends(get_document_repo),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
    workflow_repo: WorkflowRepositoryProtocol | None = Depends(  # noqa: B008
        get_optional_workflow_repo
    ),
    storage: ObjectStorageProtocol = Depends(get_object_storage),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
    embed_fn: EmbedFn = Depends(get_embed_fn),  # noqa: B008
    ocr_fn: Callable[[bytes], str] | None = Depends(get_ocr_fn),  # noqa: B008
) -> DocumentUploadResultOut:
    """Stream PDF to disk & Object Storage, then parse and index chunks in memory-safe batches.

    Set replaces_document_id when uploading a revised PDF so the old one leaves search.
    """
    if not tender_repo.get_tender_with_portal(auth.organization_id, tender_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")

    if replaces_document_id is not None and not any(
        doc.id == replaces_document_id
        for doc in doc_repo.list_documents(auth.organization_id, tender_id=tender_id)
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="replaces_document_id was not found on this tender.",
        )

    filename = file.filename or "tender.pdf"
    mime_type = (file.content_type or "application/pdf").lower()
    if "pdf" not in mime_type and not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF documents are supported for batch chunk indexing.",
        )

    tmp_path: Path | None = None
    try:
        tmp_path, sha256, _total = stream_to_temp_and_hash(
            file.file,
            max_bytes=settings.max_pdf_upload_bytes,
            suffix=".pdf",
        )
        extracted = extract_tender_metadata_from_pdf(
            file_path=tmp_path,
            filename=filename,
            sha256=sha256,
        )
        resolved_category = (
            "corrigendum"
            if document_category == "corrigendum" or extracted.document_category == "corrigendum"
            else document_category
        )
        doc_rec, pages_parsed, chunks_indexed, dedup = index_pdf_file_batched(
            organization_id=auth.organization_id,
            tender_id=tender_id,
            user_id=auth.user_id,
            filename=filename,
            mime_type="application/pdf",
            file_path=tmp_path,
            sha256=sha256,
            doc_repo=doc_repo,
            storage_backend=storage,
            embed_fn=embed_fn,
            ocr_fn=ocr_fn,
            batch_size=settings.pdf_index_batch_size,
            max_pages=settings.max_pdf_pages,
            replaces_document_id=replaces_document_id,
            document_category=resolved_category,
            extracted_tender_summary=extracted.to_snapshot(),
        )
        if workflow_repo is not None and (
            resolved_category == "corrigendum" or replaces_document_id is not None
        ):
            workflow_repo.mark_tender_recheck_required(auth.organization_id, tender_id)
        ingestion_repo.log_activity(
            organization_id=auth.organization_id,
            user_id=auth.user_id,
            action="document.uploaded",
            entity_type="document",
            entity_id=doc_rec.id,
            tender_id=tender_id,
            details={
                "filename": doc_rec.filename,
                "storage_path": doc_rec.storage_path,
                "document_category": resolved_category,
                "pages_parsed": pages_parsed,
                "chunks_indexed": chunks_indexed,
                "deduplicated": dedup,
            },
        )
        return DocumentUploadResultOut(
            document=_to_doc_out(doc_rec),
            pages_parsed=pages_parsed,
            chunks_indexed=chunks_indexed,
            deduplicated=dedup,
        )
    except UploadTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except (InvalidPdfError, NoExtractableTextError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


@router.post(
    "/analyze-upload",
    response_model=AnalyzeUploadResultOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("documents_upload", capacity=4, refill_per_minute=8))],
)
def upload_and_analyze_tender_pdf(
    request: Request,
    file: UploadFile = File(...),  # noqa: B008
    custom_title: str | None = Form(default=None),  # noqa: B008
    organization_tier: str | None = Form(default=None),  # noqa: B008
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    org_repo: OrganizationRepositoryProtocol = Depends(get_org_repo),  # noqa: B008
    doc_repo: DocumentRepositoryProtocol = Depends(get_document_repo),  # noqa: B008
    bid_repo: BidRepositoryProtocol = Depends(get_bid_repo),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
    category_repo: CategoryRepositoryProtocol | None = Depends(  # noqa: B008
        get_optional_category_repo
    ),
    workflow_repo: WorkflowRepositoryProtocol | None = Depends(  # noqa: B008
        get_optional_workflow_repo
    ),
    storage: ObjectStorageProtocol = Depends(get_object_storage),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
    embed_fn: EmbedFn = Depends(get_embed_fn),  # noqa: B008
    ocr_fn: Callable[[bytes], str] | None = Depends(get_ocr_fn),  # noqa: B008
) -> AnalyzeUploadResultOut:
    """Auto-create tender from uploaded PDF, index chunks, score eligibility & checklist."""
    filename = file.filename or "tender.pdf"
    mime_type = (file.content_type or "application/pdf").lower()
    if "pdf" not in mime_type and not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF documents are supported for automated tender analysis.",
        )

    org = org_repo.get_organization(auth.organization_id)
    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found."
        )

    tmp_path: Path | None = None
    try:
        tmp_path, sha256, _total = stream_to_temp_and_hash(
            file.file,
            max_bytes=settings.max_pdf_upload_bytes,
            suffix=".pdf",
        )
        keyword_map = category_repo.get_keyword_map() if category_repo else None
        extracted = extract_tender_metadata_from_pdf(
            file_path=tmp_path,
            filename=filename,
            sha256=sha256,
            category_keywords=keyword_map,
        )
        resolved_title = (
            custom_title.strip() if custom_title and custom_title.strip() else extracted.title
        )
        synthetic_url = f"https://uploaded.tender-intel.local/doc/{sha256[:16]}"

        tender, _created = tender_repo.upsert_tender(
            organization_id=auth.organization_id,
            portal_id=None,
            created_by_user_id=auth.user_id,
            portal_slug="uploaded-pdf",
            category=extracted.category,
            location_state=extracted.location_state,
            location_city=None,
            estimated_value_inr=extracted.estimated_value_inr,
            emd_amount_inr=extracted.emd_amount_inr,
            is_msme_exempt=extracted.is_msme_exempt,
            title=resolved_title,
            issuing_authority=extracted.issuing_authority,
            reference_number=extracted.reference_number,
            tender_url=synthetic_url,
            published_at=None,
            deadline_at=extracted.deadline_at,
            status="open",
            extra_data={
                "source": "pdf_upload",
                "filename": filename,
                "sha256": sha256,
            },
        )

        doc_rec, pages_parsed, chunks_indexed, dedup = index_pdf_file_batched(
            organization_id=auth.organization_id,
            tender_id=tender.id,
            user_id=auth.user_id,
            filename=filename,
            mime_type="application/pdf",
            file_path=tmp_path,
            sha256=sha256,
            doc_repo=doc_repo,
            storage_backend=storage,
            embed_fn=embed_fn,
            ocr_fn=ocr_fn,
            batch_size=settings.pdf_index_batch_size,
            max_pages=settings.max_pdf_pages,
            document_category=extracted.document_category,
            extracted_tender_summary=extracted.to_snapshot(),
        )

        certs = workflow_repo.list_certificates(auth.organization_id) if workflow_repo else []
        eligibility_out = build_eligibility_out(
            tender=tender,
            org=org,
            certificates=certs,
            extracted_min_turnover_inr=extracted.min_turnover_inr,
            based_on_documents=[doc_rec.filename],
        )

        chunks = doc_repo.list_tender_chunks(auth.organization_id, tender.id, limit=250)
        tier = (organization_tier or org.organization_tier or "msme").strip().lower()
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
        )
        packet_rec = bid_repo.upsert_bid_packet(
            organization_id=auth.organization_id,
            tender_id=tender.id,
            created_by_user_id=auth.user_id,
            organization_tier=tier,
            required_documents=checklist,
            generated_sections=sections,
            completeness_score=score,
            status="ready" if score == 100 else "draft",
        )
        bid_out = BidPacketOut(
            id=packet_rec.id,
            organization_id=packet_rec.organization_id,
            tender_id=packet_rec.tender_id,
            created_by_user_id=packet_rec.created_by_user_id,
            organization_tier=packet_rec.organization_tier,
            required_documents=[ChecklistItemOut(**item) for item in packet_rec.required_documents],
            generated_sections=packet_rec.generated_sections,
            completeness_score=packet_rec.completeness_score,
            status=packet_rec.status,
            created_at=packet_rec.created_at,
            updated_at=packet_rec.updated_at,
        )

        hit_models = [
            VectorChunkMatch(
                id=UUID(str(ch["id"])) if ch.get("id") else uuid4(),
                tender_id=tender.id,
                document_version_id=doc_rec.current_version_id,
                page_number=int(ch.get("page_number", 1)),
                section_path=ch.get("section_path"),
                content=str(ch.get("content", "")),
                metadata={},
                score=1.0,
            )
            for ch in chunks[:5]
            if str(ch.get("content", "")).strip()
        ]
        summary_question = (
            "Summarize the scope of work, estimated cost, EMD/MSME exemption, "
            "eligibility turnover/experience criteria, and mandatory submission requirements."
        )
        provider: LlmProviderProtocol = (
            getattr(request.app.state, "llm_provider", None) or select_llm_provider(settings)
        )
        ai_brief = (
            run_rag_agent(
                organization_id=auth.organization_id,
                user_id=auth.user_id,
                tender_id=tender.id,
                question=summary_question,
                hits=hit_models,
                provider=provider,
                ingestion_repo=ingestion_repo,
            )
            if hit_models
            else None
        )
        applicable_rules = match_applicable_rules(question=summary_question, hits=hit_models)

        ingestion_repo.log_activity(
            organization_id=auth.organization_id,
            user_id=auth.user_id,
            action="document.analyzed",
            entity_type="tender",
            entity_id=tender.id,
            tender_id=tender.id,
            details={
                "filename": doc_rec.filename,
                "pages_parsed": pages_parsed,
                "chunks_indexed": chunks_indexed,
                "eligibility_score": eligibility_out.overall_score,
            },
        )

        return AnalyzeUploadResultOut(
            tender=to_tender_out(tender),
            document=_to_doc_out(doc_rec),
            eligibility=eligibility_out,
            bid_packet=bid_out,
            extracted_requirements=[
                ExtractedRequirementOut(
                    category=r.category,
                    title=r.title,
                    detail=r.detail,
                    page_number=r.page_number,
                    severity=r.severity,
                )
                for r in extracted.requirements
            ],
            compliance_rules=[
                ComplianceRuleOut(
                    rule_code=r.rule_code,
                    title=r.title,
                    applies=r.applies,
                    explanation=r.explanation,
                )
                for r in applicable_rules
            ],
            ai_brief=ai_brief,
            pages_parsed=pages_parsed,
            chunks_indexed=chunks_indexed,
            deduplicated=dedup,
        )
    except UploadTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except (InvalidPdfError, NoExtractableTextError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


@router.get("/{document_id}/excerpt", response_model=DocumentExcerptOut)
def get_document_page_excerpt(
    document_id: UUID,
    page: int = Query(default=1, ge=1),  # noqa: B008
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    doc_repo: DocumentRepositoryProtocol = Depends(get_document_repo),  # noqa: B008
) -> DocumentExcerptOut:
    """Return page text, section headings, and scan-review flags for the Source Viewer."""
    excerpt = doc_repo.get_document_page_excerpt(
        auth.organization_id,
        document_id,
        page_number=page,
    )
    if excerpt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return DocumentExcerptOut(**excerpt)


@router.get("/{document_id}/download")
def download_tender_document(
    document_id: UUID,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    doc_repo: DocumentRepositoryProtocol = Depends(get_document_repo),  # noqa: B008
    storage: ObjectStorageProtocol = Depends(get_object_storage),  # noqa: B008
) -> Response:
    """Download or open a stored tender PDF from local storage, Supabase Storage, or source URL."""
    doc = doc_repo.get_document(auth.organization_id, document_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    local_path = storage.resolve_local_file(storage_path=doc.storage_path)
    if local_path is not None and local_path.is_file():
        return FileResponse(
            path=local_path,
            media_type=doc.mime_type,
            filename=doc.filename,
        )

    signed = storage.create_signed_download_url(storage_path=doc.storage_path)
    if signed:
        return RedirectResponse(url=signed, status_code=status.HTTP_307_TEMPORARY_REDIRECT)

    if doc.storage_path.startswith("url:"):
        return RedirectResponse(
            url=doc.storage_path[4:], status_code=status.HTTP_307_TEMPORARY_REDIRECT
        )

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Document binary is not available for download.",
    )
