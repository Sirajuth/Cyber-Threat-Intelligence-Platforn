"""OpenAI-compatible adapter (Milestone 5 §15).

Speaks the OpenAI-compatible chat-completions API, so Bazrouter, apimurah.com, or
any provider with a compatible documented API can be used by configuring a runtime
provider profile (base_url + model + credential reference). No provider-specific
URL, model name, header, or assumption is hardcoded.

Strict structured output: the adapter requests JSON and the caller validates the
parsed object against the canonical ResearchSynthesis schema.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import httpx
import structlog

from app.ai.gateway import ProviderRuntimeConfig

logger = structlog.get_logger(__name__)


class ProviderRequestError(RuntimeError):
    """A retryable provider request failure (network, 5xx, timeout)."""


class ProviderRateLimited(RuntimeError):
    """The provider returned HTTP 429 (honour Retry-After)."""


class ProviderAuthError(RuntimeError):
    """The provider rejected the credential (non-retryable)."""


@dataclass
class ProviderCompletion:
    """A provider response with usage/cost metadata (never secrets)."""

    content: str
    model: str
    usage: dict


class AmbiguousOutcome(RuntimeError):
    """A timeout/ambiguous outcome where the provider may have processed the request."""


class OpenAICompatibleAdapter:
    """Minimal OpenAI-compatible chat-completions client (§15)."""

    def __init__(self, config: ProviderRuntimeConfig) -> None:
        self._config = config

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._config.credential_configured and self._config._resolved_credential:
            # Authorization is sent only to the configured base_url over https.
            headers["Authorization"] = f"Bearer {self._config._resolved_credential}"
        return headers

    def _payload(self, messages: list[dict], *, json_mode: bool) -> dict:
        payload = {
            "model": self._config.model_identifier,
            "messages": messages,
            "temperature": self._config.default_temperature,
            "max_tokens": self._config.maximum_output_tokens,
        }
        for key, value in self._config.safe_parameters.items():
            payload[key] = value
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        return payload

    async def complete(
        self,
        *,
        messages: list[dict],
        client: httpx.AsyncClient,
        json_mode: bool = True,
    ) -> ProviderCompletion:
        """Send a bounded chat-completion request (§15, §21).

        Retries transient failures with backoff; honours HTTP 429 Retry-After.
        A timeout after the provider may have processed the request is recorded
        as an ambiguous outcome (not silently retried).
        """
        if not self._config.base_url:
            raise ProviderRequestError("Provider base_url is not configured")
        url = self._config.base_url.rstrip("/") + "/chat/completions"

        attempts = 0
        last_error: Exception | None = None
        while attempts < 3:
            attempts += 1
            try:
                response = await client.post(
                    url,
                    headers=self._headers(),
                    json=self._payload(messages, json_mode=json_mode),
                    timeout=self._config.request_timeout_seconds,
                )
            except httpx.TimeoutException as exc:
                raise AmbiguousOutcome(
                    "Provider request timed out; outcome ambiguous (may have been processed)"
                ) from exc
            except httpx.TransportError as exc:
                last_error = exc
                await _backoff(attempts)
                continue

            if response.status_code == 429:
                retry_after = _retry_after_seconds(response)
                logger.warning("provider_rate_limited", retry_after=retry_after)
                raise ProviderRateLimited(f"Provider rate limited (retry after {retry_after}s)")
            if response.status_code in (401, 403):
                raise ProviderAuthError("Provider rejected the credential")
            if response.status_code >= 500:
                last_error = ProviderRequestError(f"Provider 5xx: {response.status_code}")
                await _backoff(attempts)
                continue
            if response.status_code >= 400:
                raise ProviderRequestError(f"Provider error: {response.status_code}")

            data = response.json()
            content = _extract_content(data)
            return ProviderCompletion(
                content=content,
                model=data.get("model") or self._config.model_identifier or "",
                usage=data.get("usage") or {},
            )

        raise ProviderRequestError(f"Provider request failed after {attempts} attempts: {last_error}")


def _retry_after_seconds(response: httpx.Response) -> float:
    value = response.headers.get("Retry-After")
    try:
        return float(value) if value else 5.0
    except (TypeError, ValueError):
        return 5.0


async def _backoff(attempt: int) -> None:
    import asyncio

    await asyncio.sleep(min(2 ** attempt, 8))


def _extract_content(data: dict) -> str:
    choices = data.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    return message.get("content") or ""
