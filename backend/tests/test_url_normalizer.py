"""URL normalization tests (Milestone 2 §10/§21)."""

from __future__ import annotations

import pytest

from app.services.url_normalizer import URLNormalizationError, normalize_url
from app.services.fingerprint import _sha256


def test_lowercases_scheme_and_host():
    assert normalize_url("HTTPS://Example.COM/A") == "https://example.com/A"


def test_removes_fragment():
    assert normalize_url("https://example.com/a#section") == "https://example.com/a"


def test_removes_default_port():
    assert normalize_url("https://example.com:443/a") == "https://example.com/a"
    assert normalize_url("http://example.com:80/a") == "http://example.com/a"


def test_preserves_non_default_port():
    assert normalize_url("https://example.com:8443/a") == "https://example.com:8443/a"


def test_trailing_slash_normalized():
    assert normalize_url("https://example.com/a/") == normalize_url("https://example.com/a")


def test_removes_utm_tracking_params():
    a = normalize_url("https://example.com/a?utm_source=x&id=5")
    b = normalize_url("https://example.com/a?id=5")
    assert a == b


def test_removes_fbclid_and_gclid():
    assert normalize_url("https://example.com/a?fbclid=1&id=2") == "https://example.com/a?id=2"
    assert normalize_url("https://example.com/a?gclid=1&id=2") == "https://example.com/a?id=2"


def test_preserves_content_affecting_params():
    assert normalize_url("https://example.com/a?page=2") == "https://example.com/a?page=2"


def test_sorts_query_params():
    a = normalize_url("https://example.com/a?b=1&a=2")
    b = normalize_url("https://example.com/a?a=2&b=1")
    assert a == b


def test_idna_handling():
    # Unicode host normalizes to punycode deterministically.
    n = normalize_url("https://münchen.de/a")
    assert n.startswith("https://xn--")


def test_fingerprint_stability():
    fp1 = _sha256(normalize_url("https://Example.com/a/?utm_source=x"))
    fp2 = _sha256(normalize_url("https://example.com/a"))
    assert fp1 == fp2


def test_rejects_empty():
    with pytest.raises(URLNormalizationError):
        normalize_url("")


def test_rejects_unsupported_scheme():
    with pytest.raises(URLNormalizationError):
        normalize_url("ftp://example.com/a")


def test_rejects_overlong_url():
    with pytest.raises(URLNormalizationError):
        normalize_url("https://example.com/" + "a" * 3000)
