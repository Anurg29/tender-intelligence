import httpx
import pytest

from app.core.security import SSRFViolationError, validate_outbound_url
from app.modules.websites.connectors.base import SafeHttpClient


def _mock_resolver(host: str, _port: int | None) -> list[str]:
    mapping = {
        "portal.example.org": ["93.184.216.34"],
        "sub.portal.example.org": ["93.184.216.35"],
        "rebind.example.org": ["127.0.0.1"],
        "cloudmeta.example.org": ["169.254.169.254"],
        "private.example.org": ["10.0.0.12"],
    }
    return mapping.get(host, ["93.184.216.34"])


def test_allows_valid_domain_and_subdomain() -> None:
    url = "https://sub.portal.example.org/tenders"
    assert validate_outbound_url(url, ["portal.example.org"], resolver=_mock_resolver) == url


def test_rejects_unallowlisted_domain() -> None:
    with pytest.raises(SSRFViolationError, match="not in allowed_domains"):
        validate_outbound_url(
            "https://evil.example.com/tenders",
            ["portal.example.org"],
            resolver=_mock_resolver,
        )


def test_rejects_non_http_schemes_and_credentials() -> None:
    with pytest.raises(SSRFViolationError, match="Unsupported URL scheme"):
        validate_outbound_url("file:///etc/passwd", ["portal.example.org"], resolver=_mock_resolver)
    with pytest.raises(SSRFViolationError, match="embedded credentials"):
        validate_outbound_url(
            "https://user:pass@portal.example.org/",
            ["portal.example.org"],
            resolver=_mock_resolver,
        )


@pytest.mark.parametrize(
    "host",
    ["rebind.example.org", "cloudmeta.example.org", "private.example.org"],
)
def test_rejects_private_loopback_and_metadata_ips(host: str) -> None:
    with pytest.raises(SSRFViolationError, match="forbidden IP"):
        validate_outbound_url(f"https://{host}/", [host], resolver=_mock_resolver)


def test_safe_http_client_blocks_redirect_to_internal_ip() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://portal.example.org/start":
            return httpx.Response(302, headers={"Location": "http://169.254.169.254/latest/meta-data/"})
        return httpx.Response(200, text="should never reach")

    client = SafeHttpClient(
        transport=httpx.MockTransport(handler),
        resolver=_mock_resolver,
    )
    try:
        with pytest.raises(SSRFViolationError):
            client.get_text("https://portal.example.org/start", ["portal.example.org"])
    finally:
        client.close()
