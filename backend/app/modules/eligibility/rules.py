import base64
import hashlib
import json
import re
from datetime import UTC, datetime
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from uuid import UUID

TRACKING_QUERY_PREFIXES = ("utm_",)
TRACKING_QUERY_KEYS = frozenset({"fbclid", "gclid", "mc_cid", "mc_eid"})

VALID_JOB_TRANSITIONS: dict[str, frozenset[str]] = {
    "queued": frozenset({"running", "failed"}),
    "running": frozenset({"succeeded", "failed", "permanently_failed"}),
    "failed": frozenset({"running", "permanently_failed"}),
    "succeeded": frozenset(),
    "permanently_failed": frozenset(),
}


def collapse_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def canonicalize_url(url: str) -> str:
    """Normalize a tender URL for deterministic deduplication."""
    parsed = urlparse(url.strip())
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")

    filtered_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in TRACKING_QUERY_KEYS
        and not any(k.lower().startswith(prefix) for prefix in TRACKING_QUERY_PREFIXES)
    ]
    filtered_params.sort(key=lambda pair: (pair[0], pair[1]))
    query = urlencode(filtered_params)
    return urlunparse((scheme, netloc, path, "", query, ""))


def normalize_tender_reference(raw_ref: str | None, canonical_url: str, title: str) -> str:
    """Return cleaned tender reference or deterministic hash fallback."""
    if raw_ref:
        cleaned = collapse_whitespace(raw_ref)
        if cleaned:
            return cleaned
    raw_key = f"{canonical_url}|{collapse_whitespace(title)}".encode()
    digest = hashlib.sha256(raw_key).hexdigest()[:12]
    return f"AUTO-{digest}"


def can_transition_job(current_status: str, next_status: str) -> bool:
    """Validate ingestion job state machine transition."""
    return next_status in VALID_JOB_TRANSITIONS.get(current_status, frozenset())


def encode_tender_cursor(last_crawled_at: datetime, tender_id: UUID) -> str:
    """Encode keyset pagination cursor (last_crawled_at, id) as URL-safe base64."""
    ts = last_crawled_at if last_crawled_at.tzinfo else last_crawled_at.replace(tzinfo=UTC)
    payload = json.dumps({"ts": ts.isoformat(), "id": str(tender_id)}).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def decode_tender_cursor(cursor: str) -> tuple[datetime, UUID]:
    """Decode keyset pagination cursor back into (last_crawled_at, id)."""
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        data = json.loads(raw.decode("utf-8"))
        ts = datetime.fromisoformat(str(data["ts"]))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=UTC)
        return ts, UUID(str(data["id"]))
    except Exception as exc:
        raise ValueError("Invalid pagination cursor.") from exc
