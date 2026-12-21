import httpx

from app.modules.websites.connectors.base import SafeHttpClient
from app.modules.websites.connectors.portal_bs4 import ConfigurableBs4Connector
from tests.conftest import public_dns_resolver


def test_bs4_connector_discovers_and_parses_fixture(sample_portal_html: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            text=sample_portal_html,
            headers={"content-type": "text/html; charset=utf-8"},
        )

    client = SafeHttpClient(
        transport=httpx.MockTransport(handler),
        resolver=public_dns_resolver,
    )
    connector = ConfigurableBs4Connector()
    try:
        refs = connector.discover(
            listing_url="https://portal.example.org/tenders",
            allowed_domains=["portal.example.org"],
            scraper_config={"listing_mode": "inline_rows"},
            crawl_limits={"max_pages": 2, "max_items": 20},
            http_client=client,
        )
        assert len(refs) == 2

        parsed = [
            connector.parse_listing(
                listing_ref=ref,
                portal_slug="example_portal",
                allowed_domains=["portal.example.org"],
                scraper_config={"listing_mode": "inline_rows"},
                http_client=client,
            )
            for ref in refs
        ]

        first, second = parsed
        assert first.reference_number == "TND-2026-001"
        assert first.title == "Supply of Cloud OCR & Document Archival Platform"
        assert first.issuing_authority == "Ministry of Electronics"
        assert str(first.tender_url) == "https://portal.example.org/notices/tnd-2026-001"
        assert [str(u) for u in first.document_links] == [
            "https://portal.example.org/docs/rfp-2026-001.pdf"
        ]
        assert first.published_at is not None and first.deadline_at is not None

        assert second.reference_number == "TND-2026-002"
        assert second.status == "amended"
        assert second.published_at is not None
        assert second.published_at.day == 5 and second.published_at.month == 12
    finally:
        client.close()
