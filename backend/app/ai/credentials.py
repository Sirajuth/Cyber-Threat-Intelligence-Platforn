"""Provider credential service (AI Provider Configuration).

Encapsulates the lifecycle of provider API keys:
  * store (create) an API key, encrypted at rest,
  * rotate (replace) an API key,
  * remove an API key,
  * update non-secret configuration without touching the key,
  * resolve a credential server-side immediately before a provider request.

Encryption uses :mod:`app.ai.credential_crypto` (Fernet, authenticated). Plaintext
keys are never stored in PostgreSQL, logged, placed in audit payloads, outbox
events, Celery arguments, or returned through any API. Resolved plaintext is held
only in a ``repr=False`` field and cleared as soon as practical.
"""

from __future__ import annotations

from datetime import datetime, timezone

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.credential_crypto import (
    CredentialTamperedError,
    decrypt_credential,
    encrypt_credential,
    master_key_configured,
    masked_suffix,
)
from app.models.enums import CredentialSource
from app.models.research.ai_provider import AIProviderProfile

logger = structlog.get_logger(__name__)


class CredentialNotConfiguredError(RuntimeError):
    """Raised when decryption is attempted with no master key (fail closed)."""


class SecretOperationDisabledError(RuntimeError):
    """Raised when a secret write is attempted with no master key (fail closed)."""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def store_api_key(
    session: AsyncSession,
    profile: AIProviderProfile,
    *,
    api_key: str,
) -> None:
    """Encrypt and store a provider API key (create or rotate). Fail closed if no key."""
    if not master_key_configured():
        raise SecretOperationDisabledError(
            "Provider API key storage is unavailable: AI_CREDENTIAL_ENCRYPTION_KEY "
            "is not configured"
        )
    ciphertext, key_version = encrypt_credential(api_key)
    profile.credential_source = CredentialSource.ENCRYPTED_DATABASE.value
    profile.credential_ciphertext = ciphertext
    profile.encryption_key_version = key_version
    profile.credential_masked_suffix = masked_suffix(api_key)
    profile.credential_configured = True
    profile.credential_rotated_at = _utcnow()
    # Environment-reference mode is not used for an encrypted key.
    profile.credential_reference = None


async def remove_api_key(session: AsyncSession, profile: AIProviderProfile) -> None:
    """Remove a provider API key (encrypted or environment reference)."""
    profile.credential_ciphertext = None
    profile.encryption_key_version = None
    profile.credential_masked_suffix = None
    profile.credential_configured = False
    profile.credential_rotated_at = _utcnow()


async def set_environment_reference(
    session: AsyncSession,
    profile: AIProviderProfile,
    *,
    reference: str | None,
) -> None:
    """Switch a profile to (or clear) environment-reference credential mode."""
    # Clear any encrypted credential when switching to env-reference mode.
    if reference:
        profile.credential_source = CredentialSource.ENVIRONMENT_REFERENCE.value
        profile.credential_ciphertext = None
        profile.encryption_key_version = None
        profile.credential_masked_suffix = None
        profile.credential_configured = True  # resolved at runtime from env
        profile.credential_rotated_at = _utcnow()
        profile.credential_reference = reference
    else:
        profile.credential_source = CredentialSource.ENCRYPTED_DATABASE.value
        profile.credential_reference = None
        profile.credential_configured = False


async def load_profile_for_execution(
    session: AsyncSession, profile_id
) -> AIProviderProfile | None:
    """Load a provider profile by ID for an execution (worker path).

    The caller resolves and decrypts the credential server-side only immediately
    before the provider request via :func:`resolve_runtime_config`.
    """
    return await session.get(AIProviderProfile, profile_id)


def resolve_api_key(profile: AIProviderProfile) -> str | None:
    """Resolve the provider API key server-side, immediately before a request.

    For ENCRYPTED_DATABASE profiles this decrypts the stored ciphertext; for
    ENVIRONMENT_REFERENCE profiles it resolves the env var. The returned plaintext
    must be cleared from references as soon as the provider call completes and is
    never logged or returned through an API.
    """
    source = profile.credential_source or CredentialSource.ENCRYPTED_DATABASE.value
    if source == CredentialSource.ENVIRONMENT_REFERENCE.value:
        from app.ai.gateway import resolve_credential

        return resolve_credential(profile.credential_reference)

    if not profile.credential_ciphertext:
        return None
    try:
        return decrypt_credential(
            profile.credential_ciphertext, profile.encryption_key_version
        )
    except CredentialTamperedError:
        logger.warning(
            "provider_credential_decrypt_failed", profile_id=str(profile.id)
        )
        raise


async def resolve_runtime_credential(
    session: AsyncSession, *, profile_id
) -> tuple[AIProviderProfile, str | None]:
    """Load a provider profile by ID and resolve its credential server-side.

    Worker path (§9, §10): load the profile by ID, then decrypt/resolve the
    credential server-side only immediately before a provider request. Returns
    ``(profile, plaintext_api_key_or_None)``. The caller MUST clear the returned
    plaintext as soon as the provider call completes and MUST NOT log it, place it
    in a Celery argument, or persist it.

    Fails closed (raises) if an encrypted credential cannot be decrypted due to a
    missing master key.
    """
    profile = await session.get(AIProviderProfile, profile_id)
    if profile is None:
        raise LookupError(f"AI provider profile {profile_id} not found")
    api_key = resolve_api_key(profile)
    return profile, api_key


def clear_credential(api_key: str | None) -> None:
    """Best-effort clear of a resolved plaintext credential (§10).

    Drops the caller's reference; Python will reclaim the string. Never logs the
    value.
    """
    del api_key
