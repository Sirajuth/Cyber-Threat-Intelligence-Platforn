"""Runtime-configurable, provider-agnostic AI gateway (Milestone 5 §1, §2, §13-§15).

Extends the Foundation fail-closed ``AIService`` architecture in this package.
Credentials are resolved server-side from environment at execution time and never
returned, logged, or persisted. Provider base URL, model, timeout, token limit,
and safe parameters come from a runtime-editable provider profile.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

import httpx
import structlog

from app.models.enums import AdapterType

logger = structlog.get_logger(__name__)

# Strict credential-reference identifier format (§2).
_CREDENTIAL_REF_RE = re.compile(r"^[A-Z][A-Z0-9_]{2,127}$")

# Explicit allowlist of safe generation parameters (§1).
ALLOWED_SAFE_PARAMETERS = frozenset({
    "top_p", "frequency_penalty", "presence_penalty", "seed",
    "response_format", "max_completion_tokens",
})

# Base-URL SSRF protection: reject non-http(s) schemes and private/loopback hosts.
_PRIVATE_HOST_RE = re.compile(
    r"^(localhost|127\.|0\.0\.0\.0|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|169\.254\.|\[?::1\]?)",
    re.IGNORECASE,
)


class CredentialResolutionError(RuntimeError):
    """Raised when a credential reference cannot be resolved server-side (§2)."""


class ProviderDisabledError(RuntimeError):
    """Raised when an execution resolves to a DISABLED adapter (§1)."""


class BaseURLNotAllowedError(RuntimeError):
    """Raised when a provider base URL fails SSRF validation (§27)."""


def is_valid_credential_reference(reference: str | None) -> bool:
    """Validate a credential-reference identifier format (§2)."""
    return bool(reference) and bool(_CREDENTIAL_REF_RE.match(reference))


def resolve_credential(credential_reference: str | None) -> str | None:
    """Resolve a credential reference from the server-side environment (§2).

    Returns the secret value or None. The resolved value is never logged or
    returned through any API; only ``secret_configured`` is exposed externally.
    """
    if not credential_reference:
        return None
    if not is_valid_credential_reference(credential_reference):
        raise CredentialResolutionError(
            f"Invalid credential reference format: {credential_reference!r}"
        )
    return os.environ.get(credential_reference)


def secret_configured(credential_reference: str | None) -> bool:
    """Return whether a credential reference resolves to a non-empty secret (§2)."""
    try:
        return bool(resolve_credential(credential_reference))
    except CredentialResolutionError:
        return False


def validate_base_url(base_url: str | None) -> str | None:
    """SSRF-validate a provider base URL (§27): https, no private/loopback hosts."""
    if not base_url:
        return None
    if not base_url.startswith(("http://", "https://")):
        raise BaseURLNotAllowedError(f"Provider base URL must be http(s): {base_url!r}")
    host = base_url.split("://", 1)[1].split("/", 1)[0]
    if _PRIVATE_HOST_RE.match(host):
        raise BaseURLNotAllowedError("Provider base URL points to a restricted host")
    return base_url


@dataclass
class ProviderRuntimeConfig:
    """Resolved, credential-free runtime configuration for one execution (§1)."""

    adapter_type: AdapterType
    base_url: str | None
    model_identifier: str | None
    request_timeout_seconds: int
    maximum_output_tokens: int
    default_temperature: float
    safe_parameters: dict = field(default_factory=dict)
    credential_reference: str | None = None
    _resolved_credential: str | None = field(default=None, repr=False)

    @property
    def credential_configured(self) -> bool:
        return bool(self._resolved_credential)


def resolve_runtime_config(profile) -> ProviderRuntimeConfig:
    """Resolve a provider profile row into a runtime config (§1, §2).

    Resolves the credential server-side immediately before a provider request.
    Supports both credential sources:

    * ``ENCRYPTED_DATABASE`` (default): decrypts the stored ciphertext using the
      server-side master key (AI_CREDENTIAL_ENCRYPTION_KEY). Fails closed if the
      key is missing.
    * ``ENVIRONMENT_REFERENCE``: resolves the named server-side env var.

    The resolved plaintext is held only in a ``repr=False`` field so it is never
    logged or serialized; the caller clears it after the provider call.
    """
    adapter = AdapterType(profile.adapter_type)
    if adapter == AdapterType.DISABLED:
        raise ProviderDisabledError("AI provider adapter is DISABLED")

    base_url = validate_base_url(profile.base_url)

    # Resolve the credential server-side for either credential source.
    from app.ai.credentials import resolve_api_key

    credential = resolve_api_key(profile)

    safe_params = {
        k: v for k, v in (profile.safe_parameters or {}).items()
        if k in ALLOWED_SAFE_PARAMETERS
    }

    return ProviderRuntimeConfig(
        adapter_type=adapter,
        base_url=base_url,
        model_identifier=profile.model_identifier,
        request_timeout_seconds=profile.request_timeout_seconds,
        maximum_output_tokens=profile.maximum_output_tokens,
        default_temperature=profile.default_temperature,
        safe_parameters=safe_params,
        credential_reference=getattr(profile, "credential_reference", None),
        _resolved_credential=credential,
    )
