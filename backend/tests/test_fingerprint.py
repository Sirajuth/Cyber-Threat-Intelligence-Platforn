"""Fingerprinting service tests including URL normalization."""

from __future__ import annotations

from app.services.fingerprint import (
    content_fingerprint,
    normalize_url,
    url_fingerprint,
)


def test_url_normalization_strips_tracking():
    assert normalize_url("https://example.com/article?utm_source=x&id=5") == \
           normalize_url("https://example.com/article?id=5")


def test_url_normalization_case_insensitive_host():
    assert normalize_url("https://EXAMPLE.com/a") == normalize_url("https://example.com/a")


def test_url_normalization_default_port():
    assert normalize_url("https://example.com:443/a") == normalize_url("https://example.com/a")


def test_url_fingerprint_stable():
    assert url_fingerprint("https://example.com/a?utm_source=x") == \
           url_fingerprint("https://example.com/a")


def test_content_fingerprint_whitespace_insensitive():
    assert content_fingerprint("Hello   world") == content_fingerprint("hello world")


def test_content_fingerprint_none_safe():
    assert content_fingerprint(None) is None
    assert content_fingerprint("") is None
