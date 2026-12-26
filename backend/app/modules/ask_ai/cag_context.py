"""Thread-safe per-organization Cache-Augmented Generation (CAG) context layer."""

import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.domain.models import OrganizationRecord, TenderRecord
from app.modules.ask_ai.vector_repository import VectorChunkMatch

_CATALOG_CAP = 50
_QUERY_STOPWORDS = {
    "what",
    "which",
    "where",
    "when",
    "does",
    "this",
    "that",
    "with",
    "from",
    "have",
    "about",
    "there",
    "the",
    "for",
    "and",
    "are",
    "can",
    "how",
    "why",
    "you",
    "our",
    "should",
    "could",
    "would",
    "please",
    "tell",
    "give",
    "show",
    "list",
    "find",
    "tenders",
    "tender",
    "company",
    "apply",
}


@dataclass(frozen=True, slots=True)
class OrgCagSnapshot:
    organization_id: UUID
    org: OrganizationRecord | None
    tenders: tuple[TenderRecord, ...]
    built_at: float


class CagContextCache:
    """Bounded thread-safe in-memory TTL cache strictly partitioned by organization_id."""

    def __init__(self, *, ttl_seconds: float = 300.0, max_orgs: int = 200) -> None:
        self._ttl_seconds = ttl_seconds
        self._max_orgs = max_orgs
        self._lock = threading.Lock()
        self._entries: OrderedDict[UUID, OrgCagSnapshot] = OrderedDict()

    def get(self, organization_id: UUID, *, now: float | None = None) -> OrgCagSnapshot | None:
        ts = time.monotonic() if now is None else now
        with self._lock:
            snap = self._entries.get(organization_id)
            if snap is None:
                return None
            if (ts - snap.built_at) >= self._ttl_seconds:
                self._entries.pop(organization_id, None)
                return None
            self._entries.move_to_end(organization_id)
            return snap

    def set(self, snapshot: OrgCagSnapshot) -> None:
        with self._lock:
            self._entries[snapshot.organization_id] = snapshot
            self._entries.move_to_end(snapshot.organization_id)
            while len(self._entries) > self._max_orgs:
                self._entries.popitem(last=False)

    def invalidate(self, organization_id: UUID) -> None:
        with self._lock:
            self._entries.pop(organization_id, None)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


_SHARED_CAG_CACHE = CagContextCache(ttl_seconds=300.0, max_orgs=200)


def get_cag_cache() -> CagContextCache:
    return _SHARED_CAG_CACHE


def invalidate_org_cag_cache(organization_id: UUID) -> None:
    _SHARED_CAG_CACHE.invalidate(organization_id)


def _format_inr(amount: int | None) -> str:
    if amount is None:
        return "Not specified"
    if amount >= 10_000_000:
        return f"INR {amount / 10_000_000:.2f} Cr ({amount})"
    if amount >= 100_000:
        return f"INR {amount / 100_000:.2f} Lakh ({amount})"
    return f"INR {amount}"


def build_org_profile_hit(org: OrganizationRecord) -> VectorChunkMatch:
    """Serialize strictly the authenticated user's own organization vault as citable evidence."""
    sectors = ", ".join(org.business_categories) if org.business_categories else "Not specified"
    states = ", ".join(org.preferred_states) if org.preferred_states else "Not specified"
    certs = ", ".join(org.certifications) if org.certifications else "None listed"
    content = (
        f"Company Vault Profile — Organization: {org.name}; "
        f"Track: {org.organization_tier}; "
        f"MSME Registered: {'Yes' if org.is_msme_registered else 'No'}; "
        f"Annual Turnover: {_format_inr(org.annual_turnover_inr)}; "
        f"Max Affordable EMD: {_format_inr(org.max_emd_inr)}; "
        f"Business Sectors: {sectors}; "
        f"Preferred States: {states}; "
        f"Certifications: {certs}; "
        f"Past Projects Count: {len(org.past_projects or [])}."
    )
    return VectorChunkMatch(
        id=org.id,
        tender_id=org.id,
        document_version_id=None,
        page_number=1,
        section_path="Your Company Vault",
        content=content,
        metadata={"source_type": "org_profile", "title": org.name},
        score=0.55,
        cosine_similarity=0.55,
    )


def build_tender_catalog_hits(
    tenders: tuple[TenderRecord, ...] | list[TenderRecord],
    *,
    question: str,
    tender_id: UUID | None = None,
    category: str | None = None,
    portal_slug: str | None = None,
    issuing_authority: str | None = None,
    limit: int = 12,
) -> list[VectorChunkMatch]:
    """Filter and rank org-scoped tender metadata rows as citable CAG evidence items."""
    cat_l = (category or "").strip().lower()
    portal_l = (portal_slug or "").strip().lower()
    auth_l = (issuing_authority or "").strip().lower()
    q_terms = {
        tok
        for tok in re.findall(r"[a-z0-9]+", question.lower())
        if len(tok) > 2 and tok not in _QUERY_STOPWORDS
    }

    scored: list[tuple[float, TenderRecord]] = []
    for t in tenders[:_CATALOG_CAP]:
        if tender_id is not None and t.id != tender_id:
            continue
        if cat_l and t.category.lower() != cat_l:
            continue
        if portal_l and t.portal_slug.lower() != portal_l:
            continue
        if auth_l and auth_l not in (t.issuing_authority or "").lower():
            continue

        haystack = " ".join(
            [
                t.title,
                t.reference_number,
                t.category,
                t.issuing_authority or "",
                t.portal_slug,
                t.location_state or "",
                t.location_city or "",
                t.status,
            ]
        ).lower()
        overlap = sum(1 for tok in q_terms if tok in haystack)
        score = 0.55 + (0.08 * overlap) + (0.05 if t.status == "open" else 0.0)
        scored.append((score, t))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    selected = scored[:limit]

    hits: list[VectorChunkMatch] = []
    for score, t in selected:
        deadline_str = t.deadline_at.isoformat() if t.deadline_at else "Not specified / pending OCR"
        location = (
            ", ".join(part for part in (t.location_city, t.location_state) if part) or "India"
        )
        extra: dict[str, Any] = dict(t.extra_data or {})
        notes = str(extra.get("notes") or "").strip()
        extra_note = f" Notes: {notes}" if notes else ""
        content = (
            f"Tender Record [{t.reference_number}] — Title: {t.title}; "
            f"Authority: {t.issuing_authority or t.portal_slug}; "
            f"Portal: {t.portal_slug}; "
            f"Department/Category: {t.category}; "
            f"Location: {location}; "
            f"Status: {t.status}; "
            f"Estimated Value: {_format_inr(t.estimated_value_inr)}; "
            f"EMD: {_format_inr(t.emd_amount_inr)}; "
            f"MSME Exempt: {'Yes' if t.is_msme_exempt else 'No'}; "
            f"Deadline: {deadline_str}.{extra_note}"
        )
        hits.append(
            VectorChunkMatch(
                id=t.id,
                tender_id=t.id,
                document_version_id=None,
                page_number=1,
                section_path=f"Tender Record · {t.reference_number}",
                content=content,
                metadata={
                    "source_type": "tender_record",
                    "reference_number": t.reference_number,
                    "title": t.title,
                    "category": t.category,
                    "portal_slug": t.portal_slug,
                },
                score=min(0.99, score),
                cosine_similarity=min(0.99, score),
            )
        )
    return hits
