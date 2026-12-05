"""SSRF protection and URL validation tests."""

from __future__ import annotations

import pytest

from app.security.url_validator import URLValidationError, validate_external_url


@pytest.mark.parametrize("url", [
    "http://169.254.169.254/latest/meta-data/",
    "http://127.0.0.1:8080/admin",
    "http://localhost/secret",
    "http://10.0.0.1/internal",
    "http://192.168.1.1/router",
    "http://172.16.0.1/private",
    "http://[::1]/ipv6",
    "http://0.0.0.0/",
    "ftp://example.com/file",
    "file:///etc/passwd",
    "http://user:pass@example.com/",
    "",
])
def test_blocked_urls(url):
    with pytest.raises(URLValidationError):
        validate_external_url(url)


@pytest.mark.parametrize("url", [
    "https://example.com/feed.xml",
    "http://example.org/news",
    "https://www.cisa.gov/news-events/cybersecurity-advisories/all.xml",
])
def test_allowed_urls(url):
    assert validate_external_url(url) == url
