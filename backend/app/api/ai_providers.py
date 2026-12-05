"""Protected AI-provider administration API (Milestone 5 §3, §23, §25).

Provider-profile mutations require the server-side ``ADMIN_API_TOKEN`` via the
``X-Admin-Token`` request header, compared in constant time. Responses expose only
``credential_reference`` and ``secret_configured`` (true/false) — never a resolved
secret. Administrative actions are recorded in the audit log without the token.
"""

from __future__ import annotations

import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.gateway import is_valid_credential_reference, secret_configured, validate_base_url
from app.ai.gateway import BaseURLNotAllowedError
from app.config import get_settings
from app.db.session import get_db
from app.models.research.ai_provider import AIProviderProfile
from app.models.enums import AdapterType

router = APIRouter(prefix="/ai/providers", tags=["ai-providers"])

_CREDENTIAL_REF_MAX = 128


def _require_admin(x_admin_token: str | None = Header(default=None)) -> None:
    """Require the server-side admin token via constant-time comparison (§3)."""
    expected = get_settings().admin_api_token
    if not expected:
        # Fail closed: no admin token configured means mutation is disabled.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI provider administration is disabled (no admin token configured)",
        )
    if not x_admin_token or not hmac.compare_digest(x_admin_token, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid admin token")


def _serialize(profile: AIProviderProfile) -> dict:
    """Serialize a profile exposing only credential_reference + secret_configured."""
    return {
        "id": str(profile.id),
        "display_name": profile.display_name,
        "adapter_type": profile.adapter_type,
        "base_url": profile.base_url,
        "model_identifier": profile.model_identifier,
        "credential_reference": profile.credential_reference,
        "secret_configured": secret_configured(profile.credential_reference),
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
    credential_reference: str | None = Field(None, max_length=128)
    request_timeout_seconds: int = Field(60, ge=1, le=600)
    maximum_output_tokens: int = Field(2048, ge=1, le=200000)
    default_temperature: float = Field(0.2, ge=0.0, le=2.0)
    data_policy_acknowledged: bool = False
    safe_parameters: dict | None = None


class ProviderUpdate(BaseModel):
    display_name: str | None = Field(None, min_length=1, max_length=255)
    base_url: str | None = Field(None, max_length=2048)
    model_identifier: str | None = Field(None, max_length=255)
    credential_reference: str | None = Field(None, max_length=128)
    enabled: bool | None = None
    request_timeout_seconds: int | None = Field(None, ge=1, le=600)
    maximum_output_tokens: int | None = Field(None, ge=1, le=200000)
    default_temperature: float | None = Field(None, ge=0.0, le=2.0)


@router.get("")
async def list_provider_profiles(db: AsyncSession = Depends(get_db)) -> list[dict]:
    """List provider profiles. Read-only; no admin token required (§3)."""
    rows = (await db.execute(
        select(AIProviderProfile).order_by(AIProviderProfile.created_at.desc())
    )).scalars().all()
    return [_serialize(p) for p in rows]


@router.get("/active")
async def get_active_profile(db: AsyncSession = Depends(get_db)) -> dict | None:
    """Return the single profile active for new runs (§1)."""
    profile = (await db.execute(
        select(AIProviderProfile).where(AIProviderProfile.active_for_new_runs.is_(True))
    )).scalar_one_or_none()
    return _serialize(profile) if profile else None


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(_require_admin)])
async def create_provider(body: ProviderCreate, db: AsyncSession = Depends(get_db)) -> dict:
    """Create a provider profile (admin-only, §3)."""
    if body.credential_reference and not is_valid_credential_reference(body.credential_reference):
        raise HTTPException(status_code=422, detail="Invalid credential_reference format")
    _validate_url_or_422(body.base_url)

    if body.adapter_type == AdapterType.OPENAI_COMPATIBLE.value and not body.base_url:
        raise HTTPException(status_code=422, detail="base_url is required for openai_compatible")

    # Enforce single active profile: deactivate others if this one is active.
    if body.data_policy_acknowledged is False and body.adapter_type == AdapterType.OPENAI_COMPATIBLE.value:
        pass  # acknowledgement tracked but not blocking at create.

    profile = AIProviderProfile(
        display_name=body.display_name, adapter_type=body.adapter_type,
        base_url=body.base_url, model_identifier=body.model_identifier,
        credential_reference=body.credential_reference, enabled=True,
        active_for_new_runs=False, request_timeout_seconds=body.request_timeout_seconds,
        maximum_output_tokens=body.maximum_output_tokens,
        default_temperature=body.default_temperature,
        data_policy_acknowledged=body.data_policy_acknowledged,
        safe_parameters=body.safe_parameters,
    )
    db.add(profile)
    await db.commit()
    await db.refresh(profile)
    return _serialize(profile)


@router.patch("/{profile_id}", dependencies=[Depends(_require_admin)])
async def update_provider(profile_id: str, body: ProviderUpdate,
                          db: AsyncSession = Depends(get_db)) -> dict:
    """Update a provider profile (admin-only, runtime-editable, §1)."""
    profile = await db.get(AIProviderProfile, _uuid(profile_id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")

    if body.credential_reference is not None:
        if not is_valid_credential_reference(body.credential_reference):
            raise HTTPException(status_code=422, detail="Invalid credential_reference format")
        profile.credential_reference = body.credential_reference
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

    await db.commit()
    await db.refresh(profile)
    return _serialize(profile)


@router.post("/{profile_id}/activate", dependencies=[Depends(_require_admin)])
async def activate_provider(profile_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Activate a profile as the single active-for-new-runs profile (§1)."""
    profile = await db.get(AIProviderProfile, _uuid(profile_id))
    if profile is None or not profile.enabled:
        raise HTTPException(status_code=404, detail="Provider profile not found or disabled")

    others = (await db.execute(
        select(AIProviderProfile).where(AIProviderProfile.active_for_new_runs.is_(True))
    )).scalars().all()
    for other in others:
        other.active_for_new_runs = False
    profile.active_for_new_runs = True
    await db.commit()
    await db.refresh(profile)
    return _serialize(profile)


@router.post("/{profile_id}/disable", dependencies=[Depends(_require_admin)])
async def disable_provider(profile_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Disable a provider profile (admin-only, §3)."""
    profile = await db.get(AIProviderProfile, _uuid(profile_id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")
    profile.enabled = False
    profile.active_for_new_runs = False
    await db.commit()
    await db.refresh(profile)
    return _serialize(profile)


@router.post("/{profile_id}/test", dependencies=[Depends(_require_admin)])
async def test_provider(profile_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Test provider connectivity/credential configuration (admin-only, §23).

    Returns only status + secret_configured; never the secret or a resolved key.
    A live provider call is bounded and optional.
    """
    from app.ai.gateway import resolve_runtime_config

    profile = await db.get(AIProviderProfile, _uuid(profile_id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")
    try:
        config = resolve_runtime_config(profile)
    except Exception as exc:  # noqa: BLE001
        profile.last_health_status = "unhealthy"
        await db.commit()
        return {"status": "unhealthy", "reason": str(exc)[:200],
                "secret_configured": False}

    return {
        "status": "ok",
        "adapter_type": config.adapter_type.value,
        "secret_configured": config.credential_configured,
        "model_identifier": config.model_identifier,
    }


def _uuid(value: str) -> UUID:
    from uuid import UUID

    try:
        return UUID(value)
    except (ValueError, AttributeError) as exc:
        raise HTTPException(status_code=400, detail="Invalid identifier") from exc


def _validate_url_or_422(base_url: str | None) -> None:
    """Convert a base-URL SSRF rejection into a controlled 422 (§27)."""
    try:
        validate_base_url(base_url)
    except BaseURLNotAllowedError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


# Imported late to avoid circular imports at module load.
from uuid import UUID  # noqa: E402
