"""URL validation and SSRF protection.

Collection features retrieve external websites. User-submitted URLs must not
target internal networks, localhost, private IP ranges, or cloud metadata
endpoints (PROMPT.md section 12).
"""

from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

import structlog
import socket

logger = structlog.get_logger(__name__)


class URLValidationError(ValueError):
    """Raised when a URL fails validation or SSRF checks."""


# Hosts / IP ranges that must never be reachable through user-submitted URLs.
BLOCKED_HOSTNAMES: frozenset[str] = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata.goog",
        "instance-data",
    }
)

BLOCKED_IP_NETWORKS: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...] = (
    ipaddress.ip_network("0.0.0.0/8"),  # "this network"
    ipaddress.ip_network("10.0.0.0/8"),  # private
    ipaddress.ip_network("100.64.0.0/10"),  # CGNAT
    ipaddress.ip_network("127.0.0.0/8"),  # loopback
    ipaddress.ip_network("169.254.0.0/16"),  # link-local / cloud metadata
    ipaddress.ip_network("172.16.0.0/12"),  # private
    ipaddress.ip_network("192.0.0.0/24"),  # IETF protocol assignments
    ipaddress.ip_network("192.168.0.0/16"),  # private
    ipaddress.ip_network("198.18.0.0/15"),  # benchmarking
    ipaddress.ip_network("224.0.0.0/4"),  # multicast
    ipaddress.ip_network("240.0.0.0/4"),  # reserved
    ipaddress.ip_network("::1/128"),  # IPv6 loopback
    ipaddress.ip_network("::ffff:0:0/96"),  # IPv4-mapped
    ipaddress.ip_network("fc00::/7"),  # IPv6 unique-local
    ipaddress.ip_network("fe80::/10"),  # IPv6 link-local
)

ALLOWED_SCHEMES: frozenset[str] = frozenset({"http", "https"})

# Content types acceptable for collection (HTML, XHTML, XML feeds).
ALLOWED_CONTENT_TYPES: frozenset[str] = frozenset(
    {
        "text/html",
        "application/xhtml+xml",
        "text/xml",
        "application/xml",
        "application/rss+xml",
        "application/atom+xml",
        "application/feed+json",
        "application/json",
        "text/plain",
    }
)

# Hard application-level maximum response size (bytes).
MAX_RESPONSE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MiB

# DNS resolver timeout (seconds).
DNS_RESOLUTION_TIMEOUT = 5.0


def validate_external_url(url: str) -> str:
    """Validate a user-submitted external URL, defending against SSRF.

    Returns the validated URL string.
    Raises URLValidationError when the URL is unsafe or malformed.
    """
    if not url or not url.strip():
        raise URLValidationError("URL must not be empty.")

    candidate = url.strip()

    parsed = urlparse(candidate)
    if parsed.scheme not in ALLOWED_SCHEMES:
        raise URLValidationError(
            f"URL scheme must be http or https, got: {parsed.scheme!r}."
        )

    hostname = parsed.hostname
    if not hostname:
        raise URLValidationError("URL must include a hostname.")

    normalized_host = hostname.lower().rstrip(".")
    if normalized_host in BLOCKED_HOSTNAMES:
        raise URLValidationError(f"Access to host {hostname!r} is not allowed.")

    # Reject credentials embedded in URL.
    if parsed.username or parsed.password:
        raise URLValidationError("URLs containing embedded credentials are not allowed.")

    # Reject non-standard ports that often indicate internal services.
    if parsed.port is not None and parsed.port in {0, 22, 23, 25, 3306, 5432, 6379, 9200, 11211}:
        raise URLValidationError(f"Access to port {parsed.port} is not allowed.")

    _reject_private_ip(normalized_host)

    return candidate


def validate_resolved_addresses(hostname: str) -> list[str]:
    """Resolve hostname to IP addresses and validate each against policy.

    Prevents DNS-rebinding SSRF: even if a hostname is allowed, all resolved
    addresses must be public. Returns the list of resolved IP strings.
    Raises URLValidationError if any resolved address is restricted.
    """
    normalized_host = hostname.lower().rstrip(".")
    if normalized_host in BLOCKED_HOSTNAMES:
        raise URLValidationError(f"Access to host {hostname!r} is not allowed.")

    try:
        addr_infos = socket.getaddrinfo(
            normalized_host,
            None,
            proto=socket.IPPROTO_TCP,
        )
    except socket.gaierror as exc:
        raise URLValidationError(f"DNS resolution failed for {hostname!r}: {exc}") from exc

    resolved_ips: list[str] = []
    for _, _, _, _, sockaddr in addr_infos:
        ip_str = sockaddr[0]
        if ip_str in resolved_ips:
            continue

        try:
            addr = ipaddress.ip_address(ip_str)
        except ValueError:
            continue

        if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
            addr = addr.ipv4_mapped

        for network in BLOCKED_IP_NETWORKS:
            if addr in network:
                raise URLValidationError(
                    f"Resolved address {addr} for {hostname!r} is restricted."
                )

        resolved_ips.append(ip_str)

    if not resolved_ips:
        raise URLValidationError(f"No valid addresses resolved for {hostname!r}.")

    return resolved_ips


def is_content_type_allowed(content_type: str | None) -> bool:
    """Return True if content_type is in the allowed allowlist."""
    if not content_type:
        return False
    # Extract media type (ignore parameters like charset).
    media_type = content_type.split(";")[0].strip().lower()
    return media_type in ALLOWED_CONTENT_TYPES


def validate_response_size(size_bytes: int) -> None:
    """Reject response sizes exceeding the application maximum."""
    if size_bytes > MAX_RESPONSE_SIZE_BYTES:
        raise URLValidationError(
            f"Response size {size_bytes} bytes exceeds maximum {MAX_RESPONSE_SIZE_BYTES}."
        )


def _reject_private_ip(hostname: str) -> None:
    """Reject hostnames that are literal private/reserved IP addresses."""
    try:
        addr = ipaddress.ip_address(hostname)
    except ValueError:
        return  # Not a literal IP; DNS resolution happens at fetch time.

    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped

    for network in BLOCKED_IP_NETWORKS:
        if addr in network:
            raise URLValidationError(
                f"Access to IP address {addr} is not allowed (restricted network range)."
            )
