from app.modules.eligibility.rules import canonicalize_url, normalize_tender_reference


def test_canonicalize_url_strips_tracking_and_fragments() -> None:
    raw = "HTTPS://Portal.Example.org/tenders/123/?utm_source=mail&b=2&a=1#section"
    assert canonicalize_url(raw) == "https://portal.example.org/tenders/123?a=1&b=2"


def test_normalize_tender_reference_uses_cleaned_or_deterministic_fallback() -> None:
    assert (
        normalize_tender_reference("  TND / 2026 / 01 ", "https://a.test/1", "Title")
        == "TND / 2026 / 01"
    )
    fallback_1 = normalize_tender_reference(None, "https://a.test/1", "Title")
    fallback_2 = normalize_tender_reference("   ", "https://a.test/1", "Title")
    assert fallback_1.startswith("AUTO-")
    assert fallback_1 == fallback_2
