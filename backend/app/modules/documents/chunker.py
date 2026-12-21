"""Structure-aware chunking with stable source provenance.

The parser keeps heading context with every child chunk.  Character limits are a
last-resort safety bound; boundaries are first selected on paragraphs/sentences.
"""

import re
from collections.abc import Sequence
from typing import Any

from app.modules.eligibility.rules import collapse_whitespace

_HEADING_RE = re.compile(r"^(?:\d+(?:\.\d+)*[.)]?\s+|[A-Z][A-Z\s/&-]{5,}$)")
_SENTENCE_RE = re.compile(r"(?<=[.!?;:])\s+")


def _is_heading(line: str) -> bool:
    return bool(_HEADING_RE.match(line.strip())) and len(line) <= 180


def _split_at_boundaries(text: str, max_chars: int, overlap_chars: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    sentences = _SENTENCE_RE.split(text)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        sentence = sentence.strip()
        candidate = f"{current} {sentence}".strip()
        if current and len(candidate) > max_chars:
            chunks.append(current)
            tail = current[-overlap_chars:].strip() if overlap_chars else ""
            current = f"{tail} {sentence}".strip()
        else:
            current = candidate
    if current:
        chunks.append(current)
    # A no-punctuation document still gets bounded deterministically.
    bounded: list[str] = []
    for chunk in chunks:
        while len(chunk) > max_chars:
            cut = chunk.rfind(" ", 0, max_chars)
            cut = cut if cut > max_chars // 2 else max_chars
            bounded.append(chunk[:cut].strip())
            chunk = chunk[max(1, cut - overlap_chars) :].strip()
        if chunk:
            bounded.append(chunk)
    return bounded


def chunk_pages_structured(
    pages: Sequence[tuple[int, str]],
    *,
    source_url: str,
    max_chars: int = 900,
    overlap_chars: int = 120,
    extraction_method: str = "text",
    language: str = "und",
) -> list[dict[str, Any]]:
    """Create citation-safe child chunks while retaining a parent heading path."""
    chunks: list[dict[str, Any]] = []
    for page_number, raw_text in pages:
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
        if not lines:
            continue
        heading = f"page_{page_number}"
        paragraphs: list[tuple[str, str]] = []
        buffer: list[str] = []
        for line in lines:
            if _is_heading(line):
                if buffer:
                    paragraphs.append((heading, collapse_whitespace(" ".join(buffer))))
                    buffer = []
                heading = line[:180]
            else:
                buffer.append(line)
        if buffer:
            paragraphs.append((heading, collapse_whitespace(" ".join(buffer))))

        for section_path, paragraph in paragraphs:
            for ordinal, child in enumerate(
                _split_at_boundaries(paragraph, max_chars, overlap_chars), start=1
            ):
                if not child:
                    continue
                chunks.append(
                    {
                        "page_number": page_number,
                        "section_path": section_path,
                        "content": child,
                        "metadata": {
                            "source_url": source_url,
                            "extraction_method": extraction_method,
                            "language": language,
                            "chunk_ordinal": ordinal,
                            "parent_section": section_path,
                        },
                    }
                )
    return chunks
