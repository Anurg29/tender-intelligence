from collections.abc import Callable
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse, RedirectResponse, Response

from app.api.v1.deps import (
    get_app_settings,
    get_document_repo,
    get_embed_fn,
    get_ingestion_repo,
    get_object_storage,
    get_ocr_fn,
    get_tender_repo,
)
from app.core.auth import AuthContext, get_auth_context
from app.core.config import Settings
from app.domain.models import DocumentRecord
from app.rag.embeddings import EmbeddingUnavailableError
from app.repositories.document_repo import DocumentRepositoryProtocol
from app.repositories.ingestion_repo import IngestionRepositoryProtocol
from app.repositories.tender_repo import TenderRepositoryProtocol
from app.schemas.document import (
    DocumentOut,
    DocumentUploadResultOut,
    SignedUploadOut,
    SignedUploadRequest,
)
from app.storage.object_store import ObjectStorageProtocol, build_pdf_object_key
from app.workers.pdf_indexer import (
    NoExtractableTextError,
    UploadTooLargeError,
    index_pdf_file_batched,
    stream_to_temp_and_hash,
)
from app.workers.sync_service import EmbedFn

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


@router.post("/upload", response_model=DocumentUploadResultOut, status_code=status.HTTP_201_CREATED)
def upload_and_index_pdf(
    tender_id: UUID = Form(...),  # noqa: B008
    file: UploadFile = File(...),  # noqa: B008
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
    tender_repo: TenderRepositoryProtocol = Depends(get_tender_repo),  # noqa: B008
    doc_repo: DocumentRepositoryProtocol = Depends(get_document_repo),  # noqa: B008
    ingestion_repo: IngestionRepositoryProtocol = Depends(get_ingestion_repo),  # noqa: B008
    storage: ObjectStorageProtocol = Depends(get_object_storage),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
    embed_fn: EmbedFn | None = Depends(get_embed_fn),  # noqa: B008
    ocr_fn: Callable[[bytes], str] | None = Depends(get_ocr_fn),  # noqa: B008
) -> DocumentUploadResultOut:
    """Stream PDF to disk & Object Storage, then parse and index chunks in memory-safe batches."""
    if not tender_repo.get_tender_with_portal(auth.organization_id, tender_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")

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
        )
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
    except (NoExtractableTextError, EmbeddingUnavailableError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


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
