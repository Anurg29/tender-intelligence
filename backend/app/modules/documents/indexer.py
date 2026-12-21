import hashlib
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any, BinaryIO
from uuid import UUID

import pymupdf

from app.domain.models import DocumentRecord
from app.infrastructure.ai.embeddings import EmbedFn, embed_checked
from app.modules.ask_ai.guardrails import sanitize_untrusted_text
from app.modules.documents.parser import InvalidPdfError as InvalidPdfError
from app.modules.documents.repository import DocumentRepositoryProtocol
from app.modules.eligibility.rules import collapse_whitespace
from app.modules.websites.sync_service import _chunk_pages
from app.shared.storage.object_store import ObjectStorageProtocol, build_pdf_object_key


class UploadTooLargeError(ValueError):
    """Raised when a streamed file exceeds max_pdf_upload_bytes."""


class NoExtractableTextError(ValueError):
    """Raised when OCR is required instead of silently activating an empty index."""


def stream_to_temp_and_hash(
    source_stream: BinaryIO,
    *,
    max_bytes: int,
    suffix: str = ".pdf",
    chunk_bytes: int = 1024 * 1024,
) -> tuple[Path, str, int]:
    """Stream upload bytes to disk in 1 MB slices while computing SHA-256."""
    hasher = hashlib.sha256()
    total_size = 0
    header_checked = suffix.lower() != ".pdf"
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    tmp_path = Path(tmp.name)
    try:
        while True:
            buf = source_stream.read(chunk_bytes)
            if not buf:
                break
            if not header_checked:
                if not buf.lstrip()[:5].startswith(b"%PDF-"):
                    raise InvalidPdfError(
                        "Uploaded file is not a valid PDF (%PDF- header missing)."
                    )
                header_checked = True
            total_size += len(buf)
            if total_size > max_bytes:
                raise UploadTooLargeError(
                    f"File size exceeded limit ({total_size} > {max_bytes} bytes)."
                )
            hasher.update(buf)
            tmp.write(buf)
        if not header_checked:
            raise InvalidPdfError("Uploaded PDF file is empty.")
        tmp.flush()
    except Exception:
        tmp.close()
        tmp_path.unlink(missing_ok=True)
        raise
    tmp.close()
    return tmp_path, hasher.hexdigest(), total_size


def _flush_chunk_batch(
    *,
    organization_id: UUID,
    tender_id: UUID,
    version_id: UUID,
    pending_chunks: list[dict[str, Any]],
    doc_repo: DocumentRepositoryProtocol,
    embed_fn: EmbedFn,
) -> int:
    if not pending_chunks:
        return 0
    texts = [str(c["content"]) for c in pending_chunks]
    embeddings = embed_checked(embed_fn, texts)
    return doc_repo.append_chunk_batch(
        organization_id=organization_id,
        tender_id=tender_id,
        document_version_id=version_id,
        chunks=pending_chunks,
        embeddings=embeddings,
    )


def index_pdf_file_batched(
    *,
    organization_id: UUID,
    tender_id: UUID,
    user_id: UUID | None,
    filename: str,
    mime_type: str,
    file_path: Path,
    sha256: str,
    doc_repo: DocumentRepositoryProtocol,
    storage_backend: ObjectStorageProtocol,
    embed_fn: EmbedFn,
    ocr_fn: Callable[[bytes], str] | None = None,
    batch_size: int = 64,
    max_pages: int = 1000,
    replaces_document_id: UUID | None = None,
    document_category: str = "notice",
    extracted_tender_summary: dict[str, Any] | None = None,
) -> tuple[DocumentRecord, int, int, bool]:
    """Store large PDF in object storage and index page chunks in memory-bounded batches.

    Other documents on the tender stay searchable. Pass replaces_document_id when this PDF
    supersedes an earlier one (e.g. a revised RFP), so the obsolete text is retired.
    """
    existing = doc_repo.get_document_by_sha(organization_id, tender_id, sha256)
    # chunk_count only counts searchable chunks, so a hidden or superseded file is re-indexed.
    if existing is not None and existing.chunk_count > 0:
        if replaces_document_id is not None and replaces_document_id != existing.id:
            doc_repo.retire_document(
                organization_id=organization_id,
                tender_id=tender_id,
                document_id=replaces_document_id,
            )
        return existing, 0, existing.chunk_count, True

    object_key = build_pdf_object_key(
        organization_id=organization_id,
        tender_id=tender_id,
        sha256=sha256,
        filename=filename,
    )
    storage_path = storage_backend.store_file(
        object_key=object_key,
        file_path=file_path,
        content_type=mime_type,
    )

    page_count = 0
    indexed_chunks = 0
    ocr_pages = 0
    try:
        pdf_ctx = pymupdf.open(str(file_path))  # type: ignore[no-untyped-call]
    except Exception as exc:
        raise InvalidPdfError(f"Could not open PDF file: {exc}") from exc

    with pdf_ctx as pdf:
        if getattr(pdf, "is_encrypted", False) or getattr(pdf, "needs_pass", False):
            raise InvalidPdfError(
                "Uploaded PDF is password-protected or encrypted; decrypt it before uploading."
            )
        page_count = len(pdf)
        if page_count > max_pages:
            raise InvalidPdfError(
                f"PDF page count ({page_count}) exceeds configured limit ({max_pages})."
            )
        doc_rec, version_id = doc_repo.create_parsing_version(
            organization_id=organization_id,
            tender_id=tender_id,
            uploaded_by_user_id=user_id,
            filename=filename,
            mime_type=mime_type,
            sha256=sha256,
            storage_path=storage_path,
            parser_name="pymupdf-batched",
            page_count=page_count,
            document_category=document_category,
            scan_confidence_score=None,
            requires_scan_review=False,
            extracted_tender_summary=extracted_tender_summary,
        )

        pending_chunks: list[dict[str, Any]] = []
        for idx, page in enumerate(pdf, start=1):
            page_text = sanitize_untrusted_text(collapse_whitespace(page.get_text("text")))
            extraction_method = "text"
            if not page_text and ocr_fn is not None:
                pixmap = page.get_pixmap(
                    matrix=pymupdf.Matrix(2, 2),  # type: ignore[no-untyped-call]
                    alpha=False,
                )
                page_text = collapse_whitespace(ocr_fn(pixmap.tobytes("png")))
                extraction_method = "transformer_ocr"
                ocr_pages += 1
            if not page_text:
                continue
            page_chunks = _chunk_pages([(idx, page_text)], source_url=storage_path)
            for chunk in page_chunks:
                chunk["metadata"]["extraction_method"] = extraction_method
                if extraction_method != "text":
                    chunk["metadata"]["requires_scan_review"] = True
            pending_chunks.extend(page_chunks)
            if len(pending_chunks) >= batch_size:
                indexed_chunks += _flush_chunk_batch(
                    organization_id=organization_id,
                    tender_id=tender_id,
                    version_id=version_id,
                    pending_chunks=pending_chunks,
                    doc_repo=doc_repo,
                    embed_fn=embed_fn,
                )
                pending_chunks.clear()

        if not pending_chunks and indexed_chunks == 0:
            raise NoExtractableTextError(
                "No machine-readable text found. Route this document to OCR before indexing."
            )
        if pending_chunks:
            indexed_chunks += _flush_chunk_batch(
                organization_id=organization_id,
                tender_id=tender_id,
                version_id=version_id,
                pending_chunks=pending_chunks,
                doc_repo=doc_repo,
                embed_fn=embed_fn,
            )

        activated = doc_repo.activate_version(
            organization_id=organization_id,
            tender_id=tender_id,
            document_id=doc_rec.id,
            version_id=version_id,
            page_count=page_count,
        )
        if ocr_pages > 0:
            activated.requires_scan_review = True
            activated.scan_confidence_score = 0.72
        if replaces_document_id is not None and replaces_document_id != doc_rec.id:
            doc_repo.retire_document(
                organization_id=organization_id,
                tender_id=tender_id,
                document_id=replaces_document_id,
            )
    return activated, page_count, indexed_chunks, False
