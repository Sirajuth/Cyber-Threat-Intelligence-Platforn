"""Safe HTTP client tests with mocked HTTP (no public internet) (§13-§15)."""

from __future__ import annotations

import socket

import httpx
import pytest
import respx

from app.services.http_client import (
    ResponseTooLarge,
    SafeHTTPClient,
    TooManyRedirects,
    TransportFailed,
    UnsupportedContentType,
)


def _mock_public_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_getaddrinfo(host, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)


@respx.mock
async def test_fetch_success(monkeypatch: pytest.MonkeyPatch):
    _mock_public_dns(monkeypatch)
    respx.get("https://example.com/feed").mock(
        return_value=httpx.Response(200, text="<rss><channel/></rss>",
                                    headers={"content-type": "application/rss+xml"})
    )
    client = SafeHTTPClient()
    try:
        result = await client.fetch("https://example.com/feed")
    finally:
        await client.aclose()
    assert result.status == 200
    assert b"<rss>" in result.content


@respx.mock
async def test_redirect_to_public_followed(monkeypatch: pytest.MonkeyPatch):
    _mock_public_dns(monkeypatch)
    respx.get("https://example.com/a").mock(
        return_value=httpx.Response(301, headers={"location": "https://example.com/b"})
    )
    respx.get("https://example.com/b").mock(
        return_value=httpx.Response(200, text="ok", headers={"content-type": "text/html"})
    )
    client = SafeHTTPClient()
    try:
        result = await client.fetch("https://example.com/a")
    finally:
        await client.aclose()
    assert result.redirect_count == 1
    assert result.content == b"ok"


@respx.mock
async def test_redirect_to_private_rejected(monkeypatch: pytest.MonkeyPatch):
    _mock_public_dns(monkeypatch)
    respx.get("https://example.com/redir").mock(
        return_value=httpx.Response(302, headers={"location": "http://169.254.169.254/x"})
    )
    from app.services.http_client import SSRFBlocked

    client = SafeHTTPClient()
    try:
        with pytest.raises(SSRFBlocked):
            await client.fetch("https://example.com/redir")
    finally:
        await client.aclose()


@respx.mock
async def test_excessive_redirects(monkeypatch: pytest.MonkeyPatch):
    _mock_public_dns(monkeypatch)
    route = respx.get("https://example.com/loop").mock(
        return_value=httpx.Response(302, headers={"location": "https://example.com/loop"})
    )
    client = SafeHTTPClient(max_redirects=3)
    try:
        with pytest.raises(TooManyRedirects):
            await client.fetch("https://example.com/loop")
    finally:
        await client.aclose()


@respx.mock
async def test_oversized_response_rejected(monkeypatch: pytest.MonkeyPatch):
    _mock_public_dns(monkeypatch)
    big = b"x" * (5 * 1024 * 1024 + 100)
    respx.get("https://example.com/big").mock(
        return_value=httpx.Response(200, content=big, headers={"content-type": "text/html"})
    )
    client = SafeHTTPClient()
    try:
        with pytest.raises(ResponseTooLarge):
            await client.fetch("https://example.com/big")
    finally:
        await client.aclose()


@respx.mock
async def test_unsupported_content_type_rejected(monkeypatch: pytest.MonkeyPatch):
    _mock_public_dns(monkeypatch)
    respx.get("https://example.com/file").mock(
        return_value=httpx.Response(200, content=b"%PDF-1.4",
                                    headers={"content-type": "application/pdf"})
    )
    client = SafeHTTPClient()
    try:
        with pytest.raises(UnsupportedContentType):
            await client.fetch("https://example.com/file")
    finally:
        await client.aclose()


@respx.mock
async def test_transport_error_retryable(monkeypatch: pytest.MonkeyPatch):
    _mock_public_dns(monkeypatch)
    respx.get("https://example.com/down").mock(side_effect=httpx.ConnectError("boom"))
    client = SafeHTTPClient()
    try:
        with pytest.raises(TransportFailed) as excinfo:
            await client.fetch("https://example.com/down")
        assert excinfo.value.retryable is True
    finally:
        await client.aclose()
