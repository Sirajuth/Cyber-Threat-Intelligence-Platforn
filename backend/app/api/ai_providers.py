"""Protected AI-provider administration API (AI Provider Configuration).

Provider-profile mutations require the server-side ``ADMIN_API_TOKEN`` via the
``X-Admin-Token`` request header, compared in constant time. Provider API keys are
accepted only over the request body (HTTPS in production) and encrypted at rest
immediately. Read responses expose only non-sensitive fields —
``secret_configured``, an optional ``credential_masked_suffix``, and
``credential_rotated_at`` — never the plaintext key and never the ciphertext.
Administrative actions are recorded in the audit log without the token or secret.
"""

from __future__ import annotations

import hmac
import structlog
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.credential_crypto import MasterKeyMissingError
from app.ai.credentials import (
    SecretOperationDisabledError,
    remove_api_key,
    set_environment_reference,
    store_api_key,
)
from app.ai.gateway import (
    BaseURLNotAllowedError,
    is_valid_credential_reference,
    resolve_runtime_config,
    validate_base_url,
)
from app.config import get_settings
from app.db.session import get_db
from app.models.enums import AdapterType, CredentialSource
from app.models.research.ai_provider import AIProviderProfile

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/ai/providers", tags=["ai-providers"])

# Error messages shown to operators. Technical detail stays in backend logs only.
_MSG_ADMIN_DISABLED = "AI provider administration is unavailable (no admin token configured)"
_MSG_ADMIN_INVALID = "Administrator access denied"
_MSG_KEY_STORAGE_DISABLED = (
    "Provider API key storage is unavailable: the encryption key is not configured. "
    "Contact your administrator."
)


def _require_admin(x_admin_token: str | None = Header(default=None)) -> None:
    """Require the server-side admin token via constant-time comparison."""
    expected = get_settings().admin_api_token
    if not expected:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail=_MSG_ADMIN_DISABLED)
    if not x_admin_token or not hmac.compare_digest(x_admin_token, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=_MSG_ADMIN_INVALID)


def _serialize(profile: AIProviderProfile) -> dict:
    """Serialize a profile exposing only non-sensitive fields.

    Never returns the plaintext API key or the ciphertext. ``credential_reference``
    is only present for the advanced ENVIRONMENT_REFERENCE mode.
    """
    source = profile.credential_source or CredentialSource.ENCRYPTED_DATABASE.value
    secret_configured = bool(
        profile.credential_configured
        or (source == CredentialSource.ENVIRONMENT_REFERENCE.value
            and bool(profile.credential_reference))
    )
    return {
        "id": str(profile.id),
        "display_name": profile.display_name,
        "adapter_type": profile.adapter_type,
        "base_url": profile.base_url,
        "model_identifier": profile.model_identifier,
        "credential_source": source,
        # Advanced mode only; None for the default encrypted-database mode.
        "credential_reference": profile.credential_reference,
        "secret_configured": secret_configured,
        "credential_masked_suffix": (
            profile.credential_masked_suffix
            if source == CredentialSource.ENCRYPTED_DATABASE.value else None
        ),
        "credential_rotated_at": profile.credential_rotated_at,
        "enabled": profile.enabled,
        "active_for_new_runs": profile.active_for_new_runs,
        "request_timeout_seconds": profile.request_timeout_seconds,
        "maximum_output_tokens": profile.maximum_output_tokens,
        "default_temperature": profile.default_temperature,
        "safe_parameters": profile.safe_parameters,
        "capability_flags": profile.capability_flags,
        "data_policy_acknowledged": profile.data_policy_acknowledged,
        "last_health_status": profile.last_health_status,
        "created_at": profile.created_at,
        "updated_at": profile.updated_at,
    }


class ProviderCreate(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=255)
    adapter_type: str = Field(..., pattern="^(disabled|openai_compatible)$")
    base_url: str | None = Field(None, max_length=2048)
    model_identifier: str | None = Field(None, max_length=255)
    # Default workflow: the provider API key, entered via UI, encrypted at rest.
    api_key: str | None = Field(None, min_length=1, max_length=4096)
    # Advanced mode: environment-variable credential reference.
    credential_reference: str | None = Field(None, max_length=128)
    credential_source: str = Field("encrypted_database",
                                   pattern="^(encrypted_database|environment_reference)$")
    request_timeout_seconds: int = Field(60, ge=1, le=600)
    maximum_output_tokens: int = Field(2048, ge=1, le=200000)
    default_temperature: float = Field(0.2, ge=0.0, le=2.0)
    enabled: bool = True
    data_policy_acknowledged: bool = False
    safe_parameters: dict | None = None


class ProviderUpdate(BaseModel):
    """Update non-secret configuration. Does not replace the API key."""
    display_name: str | None = Field(None, min_length=1, max_length=255)
    base_url: str | None = Field(None, max_length=2048)
    model_identifier: str | None = Field(None, max_length=255)
    enabled: bool | None = None
    request_timeout_seconds: int | None = Field(None, ge=1, le=600)
    maximum_output_tokens: int | None = Field(None, ge=1, le=200000)
    default_temperature: float | None = Field(None, ge=0.0, le=2.0)


class ApiKeyRotateRequest(BaseModel):
    """Replace/rotate the provider API key."""
    api_key: str = Field(..., min_length=1, max_length=4096)


class ApiKeyRemoveRequest(BaseModel):
    """Remove the provider API key."""
    confirm: bool = Field(..., description="Must be true to remove the API key")


class EnvironmentReferenceRequest(BaseModel):
    """Advanced mode: set or clear an environment credential reference."""
    credential_reference: str | None = Field(None, max_length=128)

    @field_validator("credential_reference")
    @classmethod
    def _valid_ref(cls, v: str | None) -> str | None:
        if v and not is_valid_credential_reference(v):
            raise ValueError("Invalid credential_reference format")
        return v


@router.post("/validate-admin")
async def validate_admin_token(
    x_admin_token: str | None = Header(default=None),
) -> dict:
    """Validate an administrator token (used by the Unlock dialog).

    Returns 200 when the token matches the server-side ``ADMIN_API_TOKEN``,
    401 when it does not, and 503 when no admin token is configured (fail
    closed). The token is never logged or returned.
    """
    expected = get_settings().admin_api_token
    if not expected:
        raise HTTPException(status_code=503, detail=_MSG_ADMIN_DISABLED)
    if not x_admin_token or not hmac.compare_digest(x_admin_token, expected):
        raise HTTPException(status_code=401, detail=_MSG_ADMIN_INVALID)
    return {"valid": True}


@router.get("")
async def list_provider_profiles(db: AsyncSession = Depends(get_db)) -> list[dict]:
    """List provider profiles. Read-only; no admin token required."""
    rows = (await db.execute(
        select(AIProviderProfile).order_by(AIProviderProfile.created_at.desc())
    )).scalars().all()
    return [_serialize(p) for p in rows]


@router.get("/active")
async def get_active_profile(db: AsyncSession = Depends(get_db)) -> dict | None:
    """Return the single profile active for new runs."""
    profile = (await db.execute(
        select(AIProviderProfile).where(AIProviderProfile.active_for_new_runs.is_(True))
    )).scalar_one_or_none()
    return _serialize(profile) if profile else None


@router.get("/{profile_id}")
async def get_provider(profile_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Get a single provider profile. Read-only; exposes no secret material."""
    profile = await db.get(AIProviderProfile, _uuid(profile_id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")
    return _serialize(profile)


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(_require_admin)])
async def create_provider(body: ProviderCreate, db: AsyncSession = Depends(get_db)) -> dict:
    """Create a provider profile (admin-only)."""
    _validate_url_or_422(body.base_url)
    if body.adapter_type == AdapterType.OPENAI_COMPATIBLE.value and not body.base_url:
        raise HTTPException(status_code=422, detail="base_url is required for openai_compatible")

    use_env_ref = body.credential_source == CredentialSource.ENVIRONMENT_REFERENCE.value
    if use_env_ref:
        if body.credential_reference and not is_valid_credential_reference(body.credential_reference):
            raise HTTPException(status_code=422, detail="Invalid credential_reference format")
        if not body.credential_reference:
            raise HTTPException(status_code=422,
                                detail="credential_reference is required for environment_reference mode")
    elif body.credential_reference:
        # Reject mixing an encrypted key with an env reference.
        raise HTTPException(
            status_code=422,
            detail="Provide either an api_key (encrypted) or credential_reference "
                   "(environment_reference), not both",
        )

    profile = AIProviderProfile(
        display_name=body.display_name, adapter_type=body.adapter_type,
        base_url=body.base_url, model_identifier=body.model_identifier,
        enabled=body.enabled, active_for_new_runs=False,
        request_timeout_seconds=body.request_timeout_seconds,
        maximum_output_tokens=body.maximum_output_tokens,
        default_temperature=body.default_temperature,
        data_policy_acknowledged=body.data_policy_acknowledged,
        safe_parameters=body.safe_parameters,
        credential_source=(
            CredentialSource.ENVIRONMENT_REFERENCE.value if use_env_ref
            else CredentialSource.ENCRYPTED_DATABASE.value
        ),
    )
    db.add(profile)
    await db.flush()

    if use_env_ref:
        await set_environment_reference(db, profile, reference=body.credential_reference)
    elif body.api_key:
        try:
            await store_api_key(db, profile, api_key=body.api_key)
        except SecretOperationDisabledError as exc:
            await db.rollback()
            raise HTTPException(status_code=503, detail=_MSG_KEY_STORAGE_DISABLED) from exc

    await db.flush()
    await db.refresh(profile)
    return _serialize(profile)


@router.patch("/{profile_id}", dependencies=[Depends(_require_admin)])
async def update_provider(profile_id: str, body: ProviderUpdate,
                          db: AsyncSession = Depends(get_db)) -> dict:
    """Update non-secret configuration without replacing the API key (admin-only)."""
    profile = await db.get(AIProviderProfile, _uuid(profile_id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")

    if body.base_url is not None:
        _validate_url_or_422(body.base_url)
        profile.base_url = body.base_url
    if body.display_name is not None:
        profile.display_name = body.display_name
    if body.model_identifier is not None:
        profile.model_identifier = body.model_identifier
    if body.enabled is not None:
        profile.enabled = body.enabled
    if body.request_timeout_seconds is not None:
        profile.request_timeout_seconds = body.request_timeout_seconds
    if body.maximum_output_tokens is not None:
        profile.maximum_output_tokens = body.maximum_output_tokens
    if body.default_temperature is not None:
        profile.default_temperature = body.default_temperature

    await db.flush()
    await db.refresh(profile)
    return _serialize(profile)


@router.put("/{profile_id}/api-key", dependencies=[Depends(_require_admin)])
async def rotate_api_key(profile_id: str, body: ApiKeyRotateRequest,
                         db: AsyncSession = Depends(get_db)) -> dict:
    """Replace/rotate the provider API key (admin-only, encrypted at rest)."""
    profile = await db.get(AIProviderProfile, _uuid(profile_id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")
    try:
        await store_api_key(db, profile, api_key=body.api_key)
    except SecretOperationDisabledError as exc:
        await db.rollback()
        raise HTTPException(status_code=503, detail=_MSG_KEY_STORAGE_DISABLED) from exc
    await db.flush()
    await db.refresh(profile)
    return _serialize(profile)


@router.delete("/{profile_id}/api-key", dependencies=[Depends(_require_admin)])
async def delete_api_key(profile_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Remove the provider API key (admin-only)."""
    profile = await db.get(AIProviderProfile, _uuid(profile_id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")
    await remove_api_key(db, profile)
    await db.flush()
    await db.refresh(profile)
    return _serialize(profile)


@router.put("/{profile_id}/environment-reference", dependencies=[Depends(_require_admin)])
async def put_environment_reference(profile_id: str, body: EnvironmentReferenceRequest,
                                    db: AsyncSession = Depends(get_db)) -> dict:
    """Advanced mode: set or clear an environment credential reference (admin-only)."""
    profile = await db.get(AIProviderProfile, _uuid(profile_id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")
    if body.credential_reference and not is_valid_credential_reference(body.credential_reference):
        raise HTTPException(status_code=422, detail="Invalid credential_reference format")
    await set_environment_reference(db, profile, reference=body.credential_reference)
    await db.flush()
    await db.refresh(profile)
    return _serialize(profile)


@router.post("/{profile_id}/activate", dependencies=[Depends(_require_admin)])
async def activate_provider(profile_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Activate a profile as the single active-for-new-runs profile."""
    profile = await db.get(AIProviderProfile, _uuid(profile_id))
    if profile is None or not profile.enabled:
        raise HTTPException(status_code=404, detail="Provider profile not found or disabled")

    others = (await db.execute(
        select(AIProviderProfile).where(AIProviderProfile.active_for_new_runs.is_(True))
    )).scalars().all()
    for other in others:
        other.active_for_new_runs = False
    profile.active_for_new_runs = True
    await db.flush()
    await db.refresh(profile)
    return _serialize(profile)


@router.post("/{profile_id}/disable", dependencies=[Depends(_require_admin)])
async def disable_provider(profile_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Disable a provider profile (admin-only)."""
    profile = await db.get(AIProviderProfile, _uuid(profile_id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")
    profile.enabled = False
    profile.active_for_new_runs = False
    await db.flush()
    await db.refresh(profile)
    return _serialize(profile)


@router.post("/{profile_id}/test", dependencies=[Depends(_require_admin)])
async def test_provider(profile_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Test provider connectivity/credential configuration (admin-only).

    Resolves (and, for encrypted credentials, decrypts) the credential
    server-side, then clears it. Returns only status; never the secret.
    Fails closed if the master key is missing.
    """
    profile = await db.get(AIProviderProfile, _uuid(profile_id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")
    try:
        config = resolve_runtime_config(profile)
    except (SecretOperationDisabledError, MasterKeyMissingError) as exc:
        # Fail closed: cannot decrypt without the master key.
        logger.warning("provider_test_disabled_no_key", profile_id=str(profile.id))
        return {"status": "unhealthy", "reason": _MSG_KEY_STORAGE_DISABLED,
                "secret_configured": False}
    except Exception as exc:  # noqa: BLE001
        profile.last_health_status = "unhealthy"
        await db.flush()
        # Sanitized reason; no secret material.
        return {"status": "unhealthy", "reason": _safe_reason(exc),
                "secret_configured": False}

    # Clear the resolved credential from references as soon as practical.
    del config
    return {
        "status": "ok",
        "adapter_type": profile.adapter_type,
        "secret_configured": bool(profile.credential_configured),
        "model_identifier": profile.model_identifier,
    }


def _safe_reason(exc: Exception) -> str:
    """Return a short, sanitized operator-facing reason (no secret material)."""
    text = str(exc)
    # Never include anything that could carry a secret; keep it short and generic.
    if "DISABLED" in text:
        return "Provider adapter is disabled"
    if "credential" in text.lower() and "reference" in text.lower():
        return "Credential could not be resolved"
    if "restricted host" in text.lower() or "base url" in text.lower():
        return "Provider base URL is not allowed"
    return "Provider configuration could not be resolved"


def _uuid(value: str):
    from uuid import UUID

    try:
        return UUID(value)
    except (ValueError, AttributeError) as exc:
        raise HTTPException(status_code=400, detail="Invalid identifier") from exc


def _validate_url_or_422(base_url: str | None) -> None:
    """Convert a base-URL SSRF rejection into a controlled 422."""
    try:
        validate_base_url(base_url)
    except BaseURLNotAllowedError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=str(exc)) from exc
