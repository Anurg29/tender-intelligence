from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag
from pydantic import HttpUrl, TypeAdapter

from app.modules.eligibility.categorizer import classify_tender_category, extract_msme_signals
from app.modules.eligibility.rules import (
    canonicalize_url,
    collapse_whitespace,
    normalize_tender_reference,
)
from app.modules.tenders.schemas import DiscoveredListingRef, TenderNormalized
from app.modules.websites.connectors.base import SafeHttpClient, TenderConnector

_HTTP_URL_ADAPTER = TypeAdapter(HttpUrl)

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d %H:%M:%S",
    "%d-%m-%Y",
    "%d-%m-%Y %H:%M",
    "%d/%m/%Y",
    "%d/%m/%Y %H:%M",
    "%d %b %Y",
    "%d %B %Y",
)


def _parse_date(raw: str | None) -> tuple[datetime | None, str | None]:
    if not raw:
        return None, None
    cleaned = collapse_whitespace(raw)
    if not cleaned:
        return None, None
    try:
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        return (dt if dt.tzinfo else dt.replace(tzinfo=UTC)), None
    except ValueError:
        pass
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).replace(tzinfo=UTC), None
        except ValueError:
            continue
    return None, f"Unparseable date string: {cleaned!r}"


def _select_text(node: Tag, selector: str | None) -> str | None:
    if not selector:
        return None
    el = node.select_one(selector)
    if not el:
        return None
    text = collapse_whitespace(el.get_text(" ", strip=True))
    return text or None


def _select_href(node: Tag, selector: str | None, base_url: str) -> str | None:
    if not selector:
        return None
    el = node.select_one(selector)
    if not el:
        return None
    href = el.get("href")
    if not isinstance(href, str) or not href.strip():
        return None
    return urljoin(base_url, href.strip())


def _normalize_status(raw_status: str | None) -> str:
    if not raw_status:
        return "open"
    lowered = raw_status.strip().lower()
    if lowered in {"open", "closed", "cancelled", "amended", "unknown"}:
        return lowered
    if "cancel" in lowered:
        return "cancelled"
    if "amend" in lowered or "corrigend" in lowered:
        return "amended"
    if "close" in lowered or "expired" in lowered:
        return "closed"
    if "active" in lowered or "live" in lowered:
        return "open"
    return "unknown"


class ConfigurableBs4Connector(TenderConnector):
    """BeautifulSoup connector driven by per-portal CSS selectors in scraper_config."""

    DEFAULT_SELECTORS: dict[str, str] = {
        "row_selector": "tr.tender-row, .tender-item, article.tender",
        "title_selector": ".tender-title, td.title, h2, h3",
        "link_selector": "a.tender-link, td.title a, h2 a, h3 a, a[href]",
        "ref_selector": ".tender-ref, td.ref, [data-tender-ref]",
        "authority_selector": ".tender-authority, td.authority",
        "publish_date_selector": ".publish-date, td.publish-date",
        "deadline_selector": ".deadline, td.deadline",
        "status_selector": ".tender-status, td.status",
        "doc_link_selector": "a[href$='.pdf'], a.doc-link",
        "next_page_selector": "a.next-page, a[rel='next']",
    }

    def _selectors(self, scraper_config: dict[str, Any]) -> dict[str, str]:
        merged = dict(self.DEFAULT_SELECTORS)
        for key, value in (scraper_config.get("selectors") or {}).items():
            if isinstance(value, str) and value.strip():
                merged[key] = value.strip()
        return merged

    def discover(
        self,
        *,
        listing_url: str,
        allowed_domains: Sequence[str],
        scraper_config: dict[str, Any],
        crawl_limits: dict[str, Any],
        http_client: SafeHttpClient,
    ) -> list[DiscoveredListingRef]:
        selectors = self._selectors(scraper_config)
        max_pages = int(crawl_limits.get("max_pages", 3))
        max_items = int(crawl_limits.get("max_items", 100))
        listing_mode = str(scraper_config.get("listing_mode", "inline_rows"))

        refs: list[DiscoveredListingRef] = []
        seen_urls: set[str] = set()
        next_url: str | None = listing_url

        for _ in range(max_pages):
            if not next_url or len(refs) >= max_items:
                break
            html, resolved_url = http_client.get_text(next_url, allowed_domains)
            soup = BeautifulSoup(html, "lxml")

            for row in soup.select(selectors["row_selector"]):
                if len(refs) >= max_items:
                    break
                href = _select_href(row, selectors["link_selector"], resolved_url)
                if not href:
                    continue
                canonical = canonicalize_url(href)
                if canonical in seen_urls:
                    continue
                seen_urls.add(canonical)

                title_hint = _select_text(row, selectors["title_selector"])
                ref_hint = _select_text(row, selectors["ref_selector"])
                snippet = str(row) if listing_mode == "inline_rows" else None
                refs.append(
                    DiscoveredListingRef(
                        tender_url=_HTTP_URL_ADAPTER.validate_python(canonical),
                        title_hint=title_hint,
                        reference_hint=ref_hint,
                        raw_html_snippet=snippet,
                    )
                )

            next_url = _select_href(soup, selectors.get("next_page_selector"), resolved_url)

        return refs

    def parse_listing(
        self,
        *,
        listing_ref: DiscoveredListingRef,
        portal_slug: str,
        allowed_domains: Sequence[str],
        scraper_config: dict[str, Any],
        http_client: SafeHttpClient,
        category_keywords: Mapping[str, Sequence[str]] | None = None,
    ) -> TenderNormalized:
        selectors = self._selectors(scraper_config)
        tender_url_str = canonicalize_url(str(listing_ref.tender_url))

        if listing_ref.raw_html_snippet:
            soup = BeautifulSoup(listing_ref.raw_html_snippet, "lxml")
            resolved_url = tender_url_str
        else:
            html, resolved_url = http_client.get_text(tender_url_str, allowed_domains)
            soup = BeautifulSoup(html, "lxml")
            tender_url_str = canonicalize_url(resolved_url)

        warnings: list[str] = []
        title = _select_text(soup, selectors["title_selector"]) or listing_ref.title_hint
        if not title:
            title = f"Tender at {tender_url_str}"
            warnings.append("Missing title; used URL fallback.")

        raw_ref = _select_text(soup, selectors["ref_selector"]) or listing_ref.reference_hint
        reference_number = normalize_tender_reference(raw_ref, tender_url_str, title)
        if not raw_ref:
            warnings.append("Missing explicit reference_number; generated deterministic fallback.")

        authority = _select_text(soup, selectors["authority_selector"])
        published_at, pub_warn = _parse_date(_select_text(soup, selectors["publish_date_selector"]))
        deadline_at, dl_warn = _parse_date(_select_text(soup, selectors["deadline_selector"]))
        if pub_warn:
            warnings.append(f"published_at: {pub_warn}")
        if dl_warn:
            warnings.append(f"deadline_at: {dl_warn}")

        status = _normalize_status(_select_text(soup, selectors.get("status_selector")))
        full_text = collapse_whitespace(soup.get_text(" ", strip=True))
        category = classify_tender_category(title, full_text, category_keywords=category_keywords)
        msme = extract_msme_signals(full_text)

        doc_links: list[HttpUrl] = []
        seen_docs: set[str] = set()
        for anchor in soup.select(selectors["doc_link_selector"]):
            href = anchor.get("href")
            if isinstance(href, str) and href.strip():
                abs_url = canonicalize_url(urljoin(resolved_url, href.strip()))
                if abs_url not in seen_docs:
                    seen_docs.add(abs_url)
                    doc_links.append(_HTTP_URL_ADAPTER.validate_python(abs_url))

        return TenderNormalized(
            portal_slug=portal_slug,
            category=category,
            estimated_value_inr=msme.estimated_value_inr,
            emd_amount_inr=msme.emd_amount_inr,
            is_msme_exempt=msme.is_msme_exempt,
            title=title[:500],
            issuing_authority=authority[:300] if authority else None,
            reference_number=reference_number[:160],
            tender_url=_HTTP_URL_ADAPTER.validate_python(tender_url_str),
            published_at=published_at,
            deadline_at=deadline_at,
            status=status,
            document_links=doc_links,
            warnings=warnings,
            extra_data={
                "connector": "configurable_bs4",
                "document_links": [str(u) for u in doc_links],
                "warnings": warnings,
            },
        )
