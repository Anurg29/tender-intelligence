from abc import ABC, abstractmethod
from collections.abc import Sequence
from typing import Any
from urllib.parse import urljoin

import httpx

from app.core.security import (
    ResolverFn,
    SSRFViolationError,
    default_dns_resolver,
    validate_outbound_url,
)
from app.schemas.tender import DiscoveredListingRef, TenderNormalized


class CrawlFetchError(RuntimeError):
    """Raised when an outbound portal fetch fails or exceeds safety limits."""


class SafeHttpClient:
    """SSRF-safe HTTP client that validates every hop and enforces size/time bounds."""

    def __init__(
        self,
        *,
        timeout_seconds: float = 15.0,
        max_bytes: int = 5_242_880,
        user_agent: str = "TenderIntelligenceBot/0.1",
        max_redirects: int = 5,
        transport: httpx.BaseTransport | None = None,
        resolver: ResolverFn = default_dns_resolver,
    ) -> None:
        self._timeout = timeout_seconds
        self._max_bytes = max_bytes
        self._max_redirects = max_redirects
        self._resolver = resolver
        self._client = httpx.Client(
            timeout=timeout_seconds,
            follow_redirects=False,
            headers={"User-Agent": user_agent},
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def get_text(self, url: str, allowed_domains: Sequence[str]) -> tuple[str, str]:
        """Fetch URL safely, validating initial host and every redirect target."""
        current_url = validate_outbound_url(url, allowed_domains, resolver=self._resolver)
        for _ in range(self._max_redirects + 1):
            try:
                response = self._client.get(current_url)
            except httpx.HTTPError as exc:
                raise CrawlFetchError(f"HTTP fetch failed for {current_url}: {exc}") from exc

            if response.is_redirect:
                location = response.headers.get("location")
                if not location:
                    raise CrawlFetchError("Redirect response missing Location header.")
                next_url = urljoin(current_url, location)
                current_url = validate_outbound_url(
                    next_url, allowed_domains, resolver=self._resolver
                )
                continue

            if response.status_code >= 400:
                raise CrawlFetchError(
                    f"Portal returned HTTP {response.status_code} for {current_url}"
                )

            if len(response.content) > self._max_bytes:
                raise CrawlFetchError(
                    f"Response exceeded max size ({len(response.content)} > {self._max_bytes})"
                )

            content_type = response.headers.get("content-type", "").lower()
            allowed_ct = ("html", "xml", "text")
            if content_type and not any(tok in content_type for tok in allowed_ct):
                raise SSRFViolationError(f"Unexpected non-HTML content-type: {content_type}")

            return response.text, current_url

        raise CrawlFetchError(f"Exceeded max redirects ({self._max_redirects}) for {url}")


class TenderConnector(ABC):
    """Deterministic interface for portal-specific tender connectors."""

    @abstractmethod
    def discover(
        self,
        *,
        listing_url: str,
        allowed_domains: Sequence[str],
        scraper_config: dict[str, Any],
        crawl_limits: dict[str, Any],
        http_client: SafeHttpClient,
    ) -> list[DiscoveredListingRef]:
        """Discover tender listing references from a permitted portal."""

    @abstractmethod
    def parse_listing(
        self,
        *,
        listing_ref: DiscoveredListingRef,
        portal_slug: str,
        allowed_domains: Sequence[str],
        scraper_config: dict[str, Any],
        http_client: SafeHttpClient,
    ) -> TenderNormalized:
        """Parse and normalize one discovered tender listing."""
