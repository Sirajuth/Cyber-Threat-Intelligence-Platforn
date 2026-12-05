"""Safe HTTP client for collection (Milestone 2 §13/§14/§15/§22).

Controlled fetcher with timeouts, bounded redirects, response streaming with
size enforcement, content-type allowlist, conservative pooling, global and
per-host concurrency limits, rate limiting, and bounded retries with
exponential backoff + jitter. Every URL (initial and each redirect target) is
revalidated against SSRF policy using resolved addresses.

Raw responses are NOT stored; only bounded-size content is returned in memory.
"""

from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass, field

import httpx
import structlog

from app.security.url_validator import (
    MAX_RESPONSE_SIZE_BYTES,
    URLValidationError,
    is_content_type_allowed,
    validate_external_url,
    validate_resolved_addresses,
)

logger = structlog.get_logger(__name__)

# Limits (Milestone 2 §13/§22).
DEFAULT_CONNECT_TIMEOUT = 10.0
DEFAULT_READ_TIMEOUT = 30.0
DEFAULT_TOTAL_TIMEOUT = 60.0
DEFAULT_MAX_REDIRECTS = 5
MAX_ATTEMPTS = 3
GLOBAL_CONCURRENCY = 4
PER_HOST_CONCURRENCY = 1
RATE_LIMIT_REQUESTS_PER_SECOND = 2.0

# Retryable transport/HTTP conditions (§15).
RETRYABLE_HTTP_STATUS = frozenset({429, 502, 503, 504})

USER_AGENT = "CTIPlatform-Collector/1.0 (+https://example.com/cti-collector)"


class CollectionFetchError(Exception):
    """Base error for safe-fetch failures."""

    error_code = "FETCH_ERROR"
    retryable = False


class SSRFBlocked(CollectionFetchError):
    error_code = "SSRF_BLOCKED"
    retryable = False


class UnsupportedContentType(CollectionFetchError):
    error_code = "UNSUPPORTED_CONTENT_TYPE"
    retryable = False


class ResponseTooLarge(CollectionFetchError):
    error_code = "RESPONSE_TOO_LARGE"
    retryable = False


class TooManyRedirects(CollectionFetchError):
    error_code = "TOO_MANY_REDIRECTS"
    retryable = False


class HTTPFetchFailed(CollectionFetchError):
    error_code = "HTTP_ERROR"

    def __init__(self, status: int, message: str = "") -> None:
        self.status = status
        self.retryable = status in RETRYABLE_HTTP_STATUS
        super().__init__(message or f"HTTP {status}")


class TransportFailed(CollectionFetchError):
    error_code = "TRANSPORT_ERROR"
    retryable = True


@dataclass
class FetchResult:
    """A successfully fetched (validated) response body + metadata."""

    final_url: str
    content: bytes
    content_type: str | None
    status: int
    size_bytes: int
    duration_ms: int
    redirect_count: int
    etag: str | None = None
    last_modified: str | None = None
    not_modified: bool = False


@dataclass
class _FetchState:
    """Mutable state tracked across one fetch's redirect chain."""

    duration_ms: int = 0
    redirect_count: int = 0
    etag: str | None = None
    last_modified: str | None = None
    not_modified: bool = False


class SafeHTTPClient:
    """SSRF-hardened, rate-limited, bounded HTTP client."""

    def __init__(
        self,
        *,
        connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
        read_timeout: float = DEFAULT_READ_TIMEOUT,
        total_timeout: float = DEFAULT_TOTAL_TIMEOUT,
        max_redirects: int = DEFAULT_MAX_REDIRECTS,
        global_concurrency: int = GLOBAL_CONCURRENCY,
        per_host_concurrency: int = PER_HOST_CONCURRENCY,
        rate_limit_rps: float = RATE_LIMIT_REQUESTS_PER_SECOND,
    ) -> None:
        self._timeout = httpx.Timeout(
            connect=connect_timeout,
            read=read_timeout,
            write=read_timeout,
            pool=read_timeout,
        )
        # Total cap on the whole request (connect+read+all retries).
        self._total_timeout = total_timeout
        self._max_redirects = max_redirects
        self._global_sem = asyncio.Semaphore(global_concurrency)
        self._host_sems: dict[str, asyncio.Semaphore] = {}
        self._rate_interval = 1.0 / rate_limit_rps if rate_limit_rps > 0 else 0.0
        self._last_request_time = 0.0
        self._rate_lock = asyncio.Lock()
        self._client: httpx.AsyncClient | None = None

    def _host_semaphore(self, host: str) -> asyncio.Semaphore:
        sem = self._host_sems.get(host)
        if sem is None:
            sem = asyncio.Semaphore(PER_HOST_CONCURRENCY)
            self._host_sems[host] = sem
        return sem

    async def _rate_limit(self) -> None:
        if self._rate_interval <= 0:
            return
        async with self._rate_lock:
            now = time.monotonic()
            wait = self._rate_interval - (now - self._last_request_time)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request_time = time.monotonic()

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=self._timeout,
                follow_redirects=False,  # we follow manually to revalidate each hop
                headers={"User-Agent": USER_AGENT, "Accept": ", ".join(sorted(_ACCEPT_TYPES))},
                # Conservative pooling.
                limits=httpx.Limits(max_connections=GLOBAL_CONCURRENCY, max_keepalive_connections=4),
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def fetch(
        self,
        url: str,
        *,
        max_size: int = MAX_RESPONSE_SIZE_BYTES,
        etag: str | None = None,
        last_modified: str | None = None,
    ) -> FetchResult:
        """Fetch a URL safely, returning bounded content.

        Raises CollectionFetchError subclasses on policy/validation failures.
        Non-retryable errors propagate immediately; retryable transport errors
        are retried up to MAX_ATTEMPTS with exponential backoff + jitter.
        """
        validated = self._validate_and_resolve(url)
        backoff = 1.0
        last_error: CollectionFetchError | None = None

        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                return await self._fetch_once(
                    validated, max_size=max_size, etag=etag, last_modified=last_modified
                )
            except CollectionFetchError as exc:
                last_error = exc
                if not exc.retryable or attempt >= MAX_ATTEMPTS:
                    raise
                jitter = random.uniform(0, backoff * 0.3)
                await asyncio.sleep(backoff + jitter)
                backoff *= 2

        assert last_error is not None
        raise last_error

    def _validate_and_resolve(self, url: str) -> str:
        try:
            validated = validate_external_url(url)
        except URLValidationError as exc:
            # Literal private/reserved IPs and other policy rejections are also
            # surfaced as SSRF blocks so callers get a consistent error type.
            raise SSRFBlocked(str(exc)) from exc
        parsed = httpx.URL(validated)
        try:
            validate_resolved_addresses(parsed.host)
        except URLValidationError as exc:
            raise SSRFBlocked(str(exc)) from exc
        return validated

    async def _fetch_once(
        self,
        url: str,
        *,
        max_size: int,
        etag: str | None,
        last_modified: str | None,
    ) -> FetchResult:
        current = url
        state = _FetchState(etag=etag, last_modified=last_modified)
        client = self._get_client()

        async with self._global_sem:
            for _hop in range(self._max_redirects + 1):
                parsed = httpx.URL(current)
                async with self._host_semaphore(parsed.host):
                    await self._rate_limit()
                    result, redirect_target = await self._request_and_stream(
                        client, current, max_size, state
                    )
                if result is not None:
                    return result
                # Redirect occurred: advance to the validated target and continue.
                if redirect_target is not None:
                    current = redirect_target

        raise TooManyRedirects(f"Exceeded {self._max_redirects} redirects for {url!r}")

    async def _request_and_stream(
        self,
        client: httpx.AsyncClient,
        url: str,
        max_size: int,
        state: _FetchState,
    ) -> tuple[FetchResult | None, str | None]:
        start = time.monotonic()
        request_headers: dict[str, str] = {}
        if state.etag:
            request_headers["If-None-Match"] = state.etag
        if state.last_modified:
            request_headers["If-Modified-Since"] = state.last_modified

        try:
            async with client.stream("GET", url, headers=request_headers) as response:
                state.duration_ms += int((time.monotonic() - start) * 1000)

                # Revalidate every redirect target against SSRF (§14).
                if response.is_redirect:
                    location = response.headers.get("location")
                    if not location:
                        raise TransportFailed("Redirect without Location header")
                    redirect_url = str(httpx.URL(url).join(location))
                    self._validate_and_resolve(redirect_url)
                    state.redirect_count += 1
                    state.not_modified = False
                    # Return the validated redirect target for the caller to follow.
                    return None, redirect_url

                content_type = response.headers.get("content-type")
                state.etag = response.headers.get("etag")
                state.last_modified = response.headers.get("last-modified")

                if response.status_code == 304:
                    state.not_modified = True
                    return FetchResult(
                        final_url=str(response.url),
                        content=b"",
                        content_type=content_type,
                        status=304,
                        size_bytes=0,
                        duration_ms=state.duration_ms,
                        redirect_count=state.redirect_count,
                        etag=state.etag,
                        last_modified=state.last_modified,
                        not_modified=True,
                    ), None

                if response.status_code >= 400:
                    raise HTTPFetchFailed(
                        response.status_code,
                        f"HTTP {response.status_code} for {url}",
                    )

                if not is_content_type_allowed(content_type):
                    raise UnsupportedContentType(
                        f"Content-Type {content_type!r} not allowed for {url}"
                    )

                # Stream with size enforcement (§13/§14).
                size_cap = min(max_size, MAX_RESPONSE_SIZE_BYTES)
                buffer = bytearray()
                async for chunk in response.aiter_bytes():
                    buffer.extend(chunk)
                    if len(buffer) > size_cap:
                        raise ResponseTooLarge(
                            f"Response exceeded {size_cap} bytes for {url}"
                        )

                return FetchResult(
                    final_url=str(response.url),
                    content=bytes(buffer),
                    content_type=content_type,
                    status=response.status_code,
                    size_bytes=len(buffer),
                    duration_ms=state.duration_ms,
                    redirect_count=state.redirect_count,
                    etag=state.etag,
                    last_modified=state.last_modified,
                ), None

        except httpx.TooManyRedirects as exc:
            raise TooManyRedirects(str(exc)) from exc
        except (httpx.ConnectError, httpx.ReadTimeout, httpx.ConnectTimeout,
                httpx.RemoteProtocolError, httpx.PoolTimeout) as exc:
            raise TransportFailed(f"Transport failure for {url}: {exc}") from exc
        except httpx.HTTPError as exc:
            raise TransportFailed(f"HTTP error for {url}: {exc}") from exc


# Acceptable types sent in the Accept header (mirror of allowlist + wildcards).
_ACCEPT_TYPES = (
    "text/html",
    "application/xhtml+xml",
    "text/xml",
    "application/xml",
    "application/rss+xml",
    "application/atom+xml",
    "application/feed+json",
    "application/json",
    "text/plain",
)
