import hashlib
import logging
import os
from collections.abc import Callable, Mapping, Sequence
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

from bs4 import BeautifulSoup

from app.connectors.base import SafeHttpClient
from app.domain.categorizer import classify_tender_category, extract_msme_signals
from app.domain.rules import canonicalize_url, collapse_whitespace, normalize_tender_reference
from app.repositories.ingestion_repo import IngestionRepositoryProtocol
from app.repositories.tender_repo import TenderRepositoryProtocol
from app.repositories.website_repo import WebsiteRepositoryProtocol
from app.schemas.website import WebsiteSyncResultOut

logger = logging.getLogger(__name__)

EmbedFn = Callable[[list[str]], list[list[float]]]

_EMBEDDER_CACHE: dict[str, Any] = {}


def default_passage_embedder(model_name: str = "intfloat/multilingual-e5-base") -> EmbedFn:
    """Lazy-load E5 embedding model for worker passage indexing."""
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    if model_name not in _EMBEDDER_CACHE:
        from sentence_transformers import SentenceTransformer

        _EMBEDDER_CACHE[model_name] = SentenceTransformer(model_name)

    model = _EMBEDDER_CACHE[model_name]

    def _embed(texts: list[str]) -> list[list[float]]:
        passages = [f"passage: {t}" for t in texts]
        vectors = model.encode(passages, normalize_embeddings=True, show_progress_bar=False)
        return [vec.tolist() for vec in vectors]

    return _embed


def _extract_pages_from_pdf(raw_bytes: bytes) -> tuple[list[tuple[int, str]], str]:
    import pymupdf

    pages: list[tuple[int, str]] = []
    with pymupdf.open(stream=raw_bytes, filetype="pdf") as pdf:  # type: ignore[no-untyped-call]
        for idx, page in enumerate(pdf, start=1):
            txt = collapse_whitespace(page.get_text("text"))
            if txt:
                pages.append((idx, txt))
    return pages, "pymupdf"


def _extract_pages_from_html(
    raw_bytes: bytes, scraper_config: dict[str, Any]
) -> tuple[list[tuple[int, str]], str | None, str]:
    html = raw_bytes.decode("utf-8", errors="replace")
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    title_el = soup.find("title")
    page_title = collapse_whitespace(title_el.get_text(" ", strip=True)) if title_el else None

    content_selector = scraper_config.get("content_selector")
    target = soup.select_one(str(content_selector)) if content_selector else soup.body or soup
    text_body = collapse_whitespace(target.get_text(" ", strip=True)) if target else ""
    pages = [(1, text_body)] if text_body else []
    return pages, page_title, "beautifulsoup"


def _chunk_pages(
    pages: list[tuple[int, str]],
    *,
    source_url: str,
    max_chars: int = 500,
    overlap: int = 60,
) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    for page_num, page_text in pages:
        if len(page_text) <= max_chars:
            chunks.append(
                {
                    "page_number": page_num,
                    "section_path": f"page_{page_num}",
                    "content": page_text,
                    "metadata": {"source_url": source_url},
                }
            )
            continue
        start = 0
        while start < len(page_text):
            end = min(start + max_chars, len(page_text))
            chunks.append(
                {
                    "page_number": page_num,
                    "section_path": f"page_{page_num}",
                    "content": page_text[start:end].strip(),
                    "metadata": {"source_url": source_url},
                }
            )
            if end == len(page_text):
                break
            start = max(end - overlap, start + 1)
    return chunks


def sync_single_website(
    *,
    organization_id: UUID,
    website_id: UUID,
    user_id: UUID | None,
    website_repo: WebsiteRepositoryProtocol,
    tender_repo: TenderRepositoryProtocol,
    ingestion_repo: IngestionRepositoryProtocol,
    http_client: SafeHttpClient,
    embed_fn: EmbedFn | None = None,
    embedding_model_name: str = "intfloat/multilingual-e5-base",
    category_keywords: Mapping[str, Sequence[str]] | None = None,
) -> WebsiteSyncResultOut:
    """Fetch website URL from DB, detect updates, and switch active index to new info."""
    link = website_repo.get_website_link(organization_id, website_id)
    if not link:
        raise LookupError(f"WebsiteLink {website_id} not found.")

    try:
        raw_bytes, content_type, final_url = http_client.get_bytes(
            link.website_url, link.allowed_domains
        )
        canonical_final = canonicalize_url(final_url)
        is_pdf = "pdf" in content_type or canonical_final.lower().endswith(".pdf")

        if is_pdf:
            pages, parser_name = _extract_pages_from_pdf(raw_bytes)
            extracted_title = None
            mime_type = "application/pdf"
            filename = PathNameHelper.from_url(canonical_final, default="document.pdf")
        else:
            pages, extracted_title, parser_name = _extract_pages_from_html(
                raw_bytes, link.scraper_config
            )
            mime_type = "text/html"
            filename = PathNameHelper.from_url(canonical_final, default="page.html")

        normalized_text = "\n".join(text for _, text in pages)
        content_hash = hashlib.sha256(
            normalized_text.encode("utf-8") if normalized_text else raw_bytes
        ).hexdigest()

        if link.last_content_hash == content_hash:
            updated = website_repo.mark_sync_result(
                organization_id=organization_id,
                website_id=link.id,
                sync_interval_hours=link.sync_interval_hours,
                last_status="unchanged",
                last_content_hash=content_hash,
                last_error=None,
            )
            ingestion_repo.log_activity(
                organization_id=organization_id,
                user_id=user_id,
                action="website.unchanged",
                entity_type="website_link",
                entity_id=link.id,
                tender_id=link.tender_id,
                portal_id=link.portal_id,
                details={"website_url": link.website_url, "sha256": content_hash},
            )
            return WebsiteSyncResultOut(
                website_id=link.id,
                website_url=link.website_url,
                status="unchanged",
                content_changed=False,
                next_fetch_at=updated.next_fetch_at,
            )

        # Ensure a Tender record exists for the monitored link so chunks link relationally
        tender_id = link.tender_id
        if tender_id is None:
            host = (urlparse(canonical_final).hostname or "web").lower()
            portal_slug = str(link.scraper_config.get("portal_slug") or host)
            title = extracted_title or link.name
            ref_num = normalize_tender_reference(None, canonical_final, link.name)
            detected_cat = str(
                link.scraper_config.get("category")
                or classify_tender_category(
                    title,
                    normalized_text,
                    category_keywords=category_keywords,
                )
            )
            msme = extract_msme_signals(normalized_text)
            tender_rec, _ = tender_repo.upsert_tender(
                organization_id=organization_id,
                portal_id=link.portal_id,
                created_by_user_id=user_id or link.created_by_user_id,
                portal_slug=portal_slug,
                category=detected_cat,
                location_state=link.scraper_config.get("location_state"),
                location_city=link.scraper_config.get("location_city"),
                estimated_value_inr=msme.estimated_value_inr,
                emd_amount_inr=msme.emd_amount_inr,
                is_msme_exempt=msme.is_msme_exempt,
                title=title[:500],
                issuing_authority=link.scraper_config.get("issuing_authority"),
                reference_number=ref_num,
                tender_url=canonical_final,
                published_at=None,
                deadline_at=None,
                status="open",
                extra_data={"website_link_id": str(link.id)},
            )
            tender_id = tender_rec.id
            website_repo.attach_tender_id(organization_id, link.id, tender_id)

        chunks = _chunk_pages(pages, source_url=canonical_final)
        if not chunks:
            chunks = [
                {
                    "page_number": 1,
                    "section_path": "empty",
                    "content": f"Fetched empty body from {canonical_final}",
                    "metadata": {"source_url": canonical_final, "warning": "empty_extract"},
                }
            ]

        resolved_embed_fn = embed_fn or default_passage_embedder(embedding_model_name)
        embeddings = resolved_embed_fn([c["content"] for c in chunks])

        new_ver_id, chunk_count = website_repo.swap_current_document_index(
            organization_id=organization_id,
            tender_id=tender_id,
            filename=filename,
            mime_type=mime_type,
            sha256=content_hash,
            source_url=canonical_final,
            parser_name=parser_name,
            page_count=max(len(pages), 1),
            chunks=chunks,
            embeddings=embeddings,
        )
        updated = website_repo.mark_sync_result(
            organization_id=organization_id,
            website_id=link.id,
            sync_interval_hours=link.sync_interval_hours,
            last_status="ok",
            last_content_hash=content_hash,
            last_error=None,
        )
        ingestion_repo.log_activity(
            organization_id=organization_id,
            user_id=user_id,
            action="website.reindexed",
            entity_type="website_link",
            entity_id=link.id,
            tender_id=tender_id,
            portal_id=link.portal_id,
            details={
                "website_url": link.website_url,
                "new_version_id": str(new_ver_id),
                "chunks_indexed": chunk_count,
                "sha256": content_hash,
            },
        )
        return WebsiteSyncResultOut(
            website_id=link.id,
            website_url=link.website_url,
            status="ok",
            content_changed=True,
            new_version_id=new_ver_id,
            chunks_indexed=chunk_count,
            next_fetch_at=updated.next_fetch_at,
        )

    except Exception as exc:
        logger.warning("Website sync failed for %s: %s", link.website_url, exc)
        updated = website_repo.mark_sync_result(
            organization_id=organization_id,
            website_id=link.id,
            sync_interval_hours=link.sync_interval_hours,
            last_status="failed",
            last_error=str(exc)[:500],
        )
        ingestion_repo.log_activity(
            organization_id=organization_id,
            user_id=user_id,
            action="website.failed",
            entity_type="website_link",
            entity_id=link.id,
            tender_id=link.tender_id,
            portal_id=link.portal_id,
            details={"website_url": link.website_url, "error": str(exc)[:500]},
        )
        return WebsiteSyncResultOut(
            website_id=link.id,
            website_url=link.website_url,
            status="failed",
            content_changed=False,
            next_fetch_at=updated.next_fetch_at,
            error=str(exc)[:500],
        )


class PathNameHelper:
    @staticmethod
    def from_url(url: str, *, default: str) -> str:
        path = urlparse(url).path.rstrip("/")
        name = path.split("/")[-1] if path else ""
        return name[:120] if name else default
