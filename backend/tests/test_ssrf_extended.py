"""Extended SSRF/download security tests with mocked DNS (Milestone 2 §14/§21).

DNS resolution is mocked so the suite never touches the public internet.
"""

from __future__ import annotations

import socket

import pytest

from app.security.url_validator import (
    URLValidationError,
    is_content_type_allowed,
    validate_external_url,
    validate_response_size,
)


def _mock_dns(monkeypatch: pytest.MonkeyPatch, mapping: dict[str, list[str]]) -> None:
    def fake_getaddrinfo(host, *args, **kwargs):
        ips = mapping.get(host)
        if ips is None:
            raise socket.gaierror(socket.EAI_NONAME, "Name or service not known")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0)) for ip in ips]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/x",
        "http://127.0.0.1/x",
        "http://[::1]/x",
        "http://10.0.0.1/x",
        "http://192.168.1.1/x",
        "http://169.254.169.254/latest/meta-data/",
        "http://172.16.0.1/x",
        "ftp://example.com/x",
        "http://user:pass@example.com/x",
    ],
)
def test_rejects_restricted_urls(url: str):
    with pytest.raises(URLValidationError):
        validate_external_url(url)


def test_hostname_resolving_to_private_rejected(monkeypatch: pytest.MonkeyPatch):
    _mock_dns(monkeypatch, {"evil.example.com": ["10.0.0.5"]})
    # validate_external_url passes (literal host), but resolve check blocks.
    from app.security.url_validator import validate_resolved_addresses

    with pytest.raises(URLValidationError):
        validate_resolved_addresses("evil.example.com")


def test_hostname_resolving_public_allowed(monkeypatch: pytest.MonkeyPatch):
    from app.security.url_validator import validate_resolved_addresses

    _mock_dns(monkeypatch, {"good.example.com": ["93.184.216.34"]})
    ips = validate_resolved_addresses("good.example.com")
    assert "93.184.216.34" in ips


def test_dns_failure_rejected(monkeypatch: pytest.MonkeyPatch):
    from app.security.url_validator import validate_resolved_addresses

    _mock_dns(monkeypatch, {})  # nothing resolves
    with pytest.raises(URLValidationError):
        validate_resolved_addresses("nonexistent.example.com")


@pytest.mark.parametrize(
    "ctype,expected",
    [
        ("text/html", True),
        ("application/rss+xml", True),
        ("application/atom+xml", True),
        ("application/pdf", False),
        ("application/zip", False),
        ("application/octet-stream", False),
        ("text/html; charset=utf-8", True),
        (None, False),
    ],
)
def test_content_type_allowlist(ctype: str | None, expected: bool):
    assert is_content_type_allowed(ctype) is expected


def test_response_size_limit():
    from app.security.url_validator import MAX_RESPONSE_SIZE_BYTES

    validate_response_size(MAX_RESPONSE_SIZE_BYTES)  # at limit ok
    with pytest.raises(URLValidationError):
        validate_response_size(MAX_RESPONSE_SIZE_BYTES + 1)
