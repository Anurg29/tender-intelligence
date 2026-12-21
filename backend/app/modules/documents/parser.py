import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import pymupdf

from app.modules.eligibility.categorizer import classify_tender_category, extract_msme_signals
from app.modules.eligibility.rules import collapse_whitespace, normalize_tender_reference


class InvalidPdfError(ValueError):
    """Raised when an upload fails magic-byte check, is encrypted, corrupt, or oversized."""

_INDIAN_STATES: tuple[str, ...] = (
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chhattisgarh",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
    "Delhi",
    "New Delhi",
    "Chandigarh",
    "Puducherry",
    "Jammu and Kashmir",
    "Ladakh",
)

_REF_RE = re.compile(
    r"(?:NIT|Tender|Bid|RFP|RFQ|Ref(?:erence)?|GeM|GEM)\s*(?:No\.?|ID|Number|Ref)?\s*[:\-]?\s*"
    r"([A-Z0-9][A-Z0-9/\-_]{4,40})",
    re.IGNORECASE,
)

_TITLE_PREFIX_RE = re.compile(
    r"(?:Name\s+of\s+(?:Work|Project|Tender)|Subject|Tender\s+Title|Brief\s+Scope)\s*[:\-]\s*(.+)",
    re.IGNORECASE,
)

_AUTHORITY_RE = re.compile(
    r"(?:Issuing\s+Authority|Department|Ministry\s+of|Office\s+of\s+the|"
    r"Municipal\s+Corporation(?:\s+of)?|Public\s+Works\s+Department|PWD|CPWD|NHAI|AIIMS|MSEDCL)"
    r"([^\n.;]{3,90})",
    re.IGNORECASE,
)

_DEADLINE_SECTION_RE = re.compile(
    r"(?:closing\s+date|last\s+date|submission\s+deadline|bid\s+end\s+date|due\s+date)"
    r"[^0-9A-Za-z]{0,20}([0-9]{1,4}[-/ ][0-9A-Za-z]{2,9}[-/ ][0-9]{2,4})",
    re.IGNORECASE,
)

_TURNOVER_RE = re.compile(
    r"(?:minimum\s+(?:average\s+)?annual\s+turnover|annual\s+turnover(?:\s+of)?)\D{0,40}?"
    r"(?:inr|rs\.?|₹)\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*(lakhs?|lacs?|crores?|cr)?",
    re.IGNORECASE,
)

_DATE_FORMATS = (
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%Y-%m-%d",
    "%d %b %Y",
    "%d %B %Y",
    "%d-%b-%Y",
    "%d-%B-%Y",
)

_REQUIREMENT_PATTERNS: tuple[
    tuple[str, str, Literal["mandatory", "advisory", "risk"], tuple[str, ...]], ...
] = (
    (
        "financial",
        "Annual Turnover & Financial Standing",
        "mandatory",
        ("turnover", "net worth", "solvency", "balance sheet", "audited"),
    ),
    (
        "financial",
        "Earnest Money Deposit (EMD) & Exemption",
        "mandatory",
        ("earnest money", "emd", "bid security", "exemption", "udyam", "msme"),
    ),
    (
        "experience",
        "Past Experience & Similar Work Orders",
        "mandatory",
        ("similar work", "work order", "completion certificate", "experience"),
    ),
    (
        "tax-compliance",
        "Statutory Tax Registrations (GST / PAN)",
        "mandatory",
        ("gstin", "gst registration", "pan card", "income tax"),
    ),
    (
        "technical",
        "Technical Certifications & Quality Standards",
        "advisory",
        ("iso ", "bis ", "oem", "calibration", "quality certificate", "make in india"),
    ),
    (
        "risk-legal",
        "Penalty, Liquidated Damages & Debarment",
        "risk",
        ("liquidated damages", "penalty", "blacklisting", "debarment", "forfeit", "termination"),
    ),
)


@dataclass(frozen=True, slots=True)
class ExtractedRequirement:
    category: str
    title: str
    detail: str
    page_number: int
    severity: Literal["mandatory", "advisory", "risk"]


@dataclass(frozen=True, slots=True)
class ExtractedPdfMetadata:
    title: str
    reference_number: str
    issuing_authority: str | None
    location_state: str | None
    category: str
    estimated_value_inr: int | None
    emd_amount_inr: int | None
    min_turnover_inr: int | None
    is_msme_exempt: bool
    deadline_at: datetime | None
    document_category: Literal["notice", "corrigendum", "annexure", "boq"]
    requirements: list[ExtractedRequirement]

    def to_snapshot(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "estimated_value_inr": self.estimated_value_inr,
            "emd_amount_inr": self.emd_amount_inr,
            "min_turnover_inr": self.min_turnover_inr,
            "is_msme_exempt": self.is_msme_exempt,
            "deadline_at": self.deadline_at.isoformat() if self.deadline_at else None,
        }


def _parse_deadline(raw_text: str) -> datetime | None:
    match = _DEADLINE_SECTION_RE.search(raw_text)
    if not match:
        return None
    candidate = collapse_whitespace(match.group(1))
    for fmt in _DATE_FORMATS:
        try:
            dt = datetime.strptime(candidate, fmt).replace(tzinfo=UTC)
            return dt
        except ValueError:
            continue
    return None


def _detect_state(raw_text: str) -> str | None:
    lowered = raw_text.lower()
    for state in _INDIAN_STATES:
        if re.search(rf"\b{re.escape(state.lower())}\b", lowered):
            return "Delhi" if state == "New Delhi" else state
    return None


def _detect_title(first_page_lines: list[str], filename: str) -> str:
    for line in first_page_lines:
        pref = _TITLE_PREFIX_RE.search(line)
        if pref:
            cleaned = collapse_whitespace(pref.group(1))
            if len(cleaned) >= 8:
                return cleaned[:450]

    for line in first_page_lines:
        cleaned = collapse_whitespace(line)
        if len(cleaned) >= 18 and not cleaned.lower().startswith(("nit no", "ref", "page ")):
            return cleaned[:450]

    stem = Path(filename).stem.replace("_", " ").replace("-", " ")
    return collapse_whitespace(stem)[:450] or "Uploaded Tender Document"


def _detect_authority(first_pages_text: str) -> str | None:
    for raw_line in first_pages_text.splitlines():
        line = collapse_whitespace(raw_line)
        if len(line) < 6:
            continue
        if _AUTHORITY_RE.search(line):
            cleaned = re.sub(
                r"^Issuing\s+Authority\s*[:\-]\s*", "", line, flags=re.IGNORECASE
            ).strip()
            return cleaned[:240]
    return None


def extract_requirements_from_pages(
    pages: Sequence[tuple[int, str]], *, max_items: int = 12
) -> list[ExtractedRequirement]:
    """Scan numbered pages and extract concrete requirement/risk clauses with citations."""
    extracted: list[ExtractedRequirement] = []
    seen_titles: set[str] = set()

    for page_num, raw_text in pages:
        sentences = re.split(r"(?<=[.!?])\s+|\n+", raw_text)
        for sentence in sentences:
            cleaned = collapse_whitespace(sentence)
            if len(cleaned) < 20:
                continue
            lowered = cleaned.lower()
            for cat, title, severity, keywords in _REQUIREMENT_PATTERNS:
                if title in seen_titles:
                    continue
                if any(kw in lowered for kw in keywords):
                    seen_titles.add(title)
                    extracted.append(
                        ExtractedRequirement(
                            category=cat,
                            title=title,
                            detail=cleaned[:280],
                            page_number=page_num,
                            severity=severity,
                        )
                    )
                    if len(extracted) >= max_items:
                        return extracted
    return extracted


def extract_requirements_from_chunks(
    chunks: Sequence[Mapping[str, Any]], *, max_items: int = 12
) -> list[ExtractedRequirement]:
    """Extract requirement clauses from already-indexed document chunks."""
    pages = [
        (int(ch.get("page_number", 1)), str(ch.get("content", "")))
        for ch in chunks
        if str(ch.get("content", "")).strip()
    ]
    return extract_requirements_from_pages(pages, max_items=max_items)


def extract_tender_metadata_from_pdf(
    *,
    file_path: Path,
    filename: str,
    sha256: str,
    category_keywords: Mapping[str, Sequence[str]] | None = None,
    max_scan_pages: int = 25,
) -> ExtractedPdfMetadata:
    """Parse initial pages of an uploaded PDF to auto-populate tender fields & clauses."""
    pages: list[tuple[int, str]] = []
    first_page_raw = ""
    try:
        pdf_ctx = pymupdf.open(str(file_path))  # type: ignore[no-untyped-call]
    except Exception as exc:
        raise InvalidPdfError(f"Could not open PDF file: {exc}") from exc

    with pdf_ctx as pdf:
        if getattr(pdf, "is_encrypted", False) or getattr(pdf, "needs_pass", False):
            raise InvalidPdfError(
                "Uploaded PDF is password-protected or encrypted; decrypt it before uploading."
            )
        for idx, page in enumerate(pdf, start=1):
            if idx > max_scan_pages:
                break
            raw = page.get_text("text") or ""
            if idx == 1:
                first_page_raw = raw
            cleaned = collapse_whitespace(raw)
            if cleaned:
                pages.append((idx, cleaned))

    combined_text = "\n".join(txt for _, txt in pages)
    first_lines = [ln for ln in first_page_raw.splitlines() if ln.strip()]
    title = _detect_title(first_lines, filename)

    ref_match = _REF_RE.search(first_page_raw or combined_text)
    raw_ref = ref_match.group(1).strip(".,;:") if ref_match else None
    synthetic_url = f"https://uploaded.tender-intel.local/doc/{sha256[:16]}"
    ref_number = normalize_tender_reference(raw_ref, synthetic_url, title)

    msme = extract_msme_signals(combined_text)
    turnover_match = _TURNOVER_RE.search(combined_text)
    min_turnover: int | None = None
    if turnover_match:
        from app.modules.eligibility.categorizer import _parse_inr_amount

        min_turnover = _parse_inr_amount(turnover_match.group(1), turnover_match.group(2))

    lowered_doc = f"{filename} {combined_text[:1200]}".lower()
    doc_cat: Literal["notice", "corrigendum", "annexure", "boq"] = "notice"
    if any(k in lowered_doc for k in ("corrigendum", "amendment", "addendum")):
        doc_cat = "corrigendum"
    elif "boq" in lowered_doc or "bill of quantities" in lowered_doc:
        doc_cat = "boq"

    category = classify_tender_category(title, combined_text, category_keywords=category_keywords)
    requirements = extract_requirements_from_pages(pages)

    return ExtractedPdfMetadata(
        title=title,
        reference_number=ref_number,
        issuing_authority=_detect_authority(first_page_raw or combined_text[:2500]),
        location_state=_detect_state(combined_text[:6000]),
        category=category,
        estimated_value_inr=msme.estimated_value_inr,
        emd_amount_inr=msme.emd_amount_inr,
        min_turnover_inr=min_turnover,
        is_msme_exempt=msme.is_msme_exempt,
        deadline_at=_parse_deadline(combined_text[:8000]),
        document_category=doc_cat,
        requirements=requirements,
    )
