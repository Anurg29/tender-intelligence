import ipaddress
import socket
from collections.abc import Callable, Sequence
from urllib.parse import urlparse


class SSRFViolationError(ValueError):
    """Raised when an outbound URL fails allowlist or IP safety validation."""


ResolverFn = Callable[[str, int | None], list[str]]


def default_dns_resolver(host: str, port: int | None) -> list[str]:
    """Resolve hostname to unique IP strings."""
    try:
        infos = socket.getaddrinfo(host, port or 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise SSRFViolationError(f"DNS resolution failed for host: {host}") from exc
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        ip = str(sockaddr[0])
        if ip not in ips:
            ips.append(ip)
    return ips


def _is_forbidden_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _host_matches_allowlist(host: str, allowed_domains: Sequence[str]) -> bool:
    normalized_host = host.lower().rstrip(".")
    for raw_domain in allowed_domains:
        domain = raw_domain.lower().strip().lstrip(".").rstrip(".")
        if not domain:
            continue
        if normalized_host == domain or normalized_host.endswith(f".{domain}"):
            return True
    return False


def validate_outbound_url(
    url: str,
    allowed_domains: Sequence[str],
    resolver: ResolverFn = default_dns_resolver,
) -> str:
    """Validate URL scheme, domain allowlist, and resolved public IP addresses."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise SSRFViolationError(f"Unsupported URL scheme: {parsed.scheme!r}")
    if not parsed.hostname:
        raise SSRFViolationError("URL is missing a hostname.")
    if parsed.username or parsed.password:
        raise SSRFViolationError("URLs containing embedded credentials are forbidden.")
    if not allowed_domains:
        raise SSRFViolationError("No allowed_domains configured for outbound crawl.")

    host = parsed.hostname.lower().rstrip(".")
    if not _host_matches_allowlist(host, allowed_domains):
        raise SSRFViolationError(f"Host {host!r} is not in allowed_domains.")

    # Reject IP-literal hostnames pointing to non-public ranges before DNS
    try:
        if _is_forbidden_ip(host):
            raise SSRFViolationError(f"Direct IP target {host!r} is forbidden.")
    except ValueError:
        pass

    resolved_ips = resolver(host, parsed.port)
    if not resolved_ips:
        raise SSRFViolationError(f"Host {host!r} resolved to no IP addresses.")
    for ip_str in resolved_ips:
        if _is_forbidden_ip(ip_str):
            raise SSRFViolationError(f"Host {host!r} resolved to forbidden IP {ip_str!r}.")

    return url.strip()
