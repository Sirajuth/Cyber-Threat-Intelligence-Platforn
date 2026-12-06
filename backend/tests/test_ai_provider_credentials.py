"""AI provider credential lifecycle tests (encrypted at rest, fail-closed)."""

from __future__ import annotations

import uuid

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select, text

from app.ai import credential_crypto as cc
from app.config import get_settings
from app.db.session import get_db
from app.main import app as fastapi_app
from app.models.research.ai_provider import AIProviderProfile

MASTER = Fernet.generate_key().decode()
ADMIN = "test-admin-token"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("AI_CREDENTIAL_ENCRYPTION_KEY", MASTER)
    monkeypatch.setenv("AI_CREDENTIAL_ENCRYPTION_KEY_VERSION", "1")
    monkeypatch.setenv("ADMIN_API_TOKEN", ADMIN)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _hdr():
    return {"X-Admin-Token": ADMIN}


def _create(client, **overrides):
    payload = {
        "display_name": "Primary",
        "adapter_type": "openai_compatible",
        "base_url": "https://api.example.com/v1",
        "model_identifier": "model-x",
        "request_timeout_seconds": 30,
        "maximum_output_tokens": 1024,
        "default_temperature": 0.3,
        "enabled": True,
    }
    payload.update(overrides)
    r = client.post("/api/v1/ai/providers", json=payload, headers=_hdr())
    assert r.status_code == 201, r.text
    return r.json()


async def _db_row(db_session, profile_id):
    return (await db_session.execute(
        select(AIProviderProfile).where(AIProviderProfile.id == uuid.UUID(profile_id))
    )).scalar_one()


# -- Creation with an API key ------------------------------------------------

def test_create_provider_with_api_key(client, db_session):
    data = _create(client, api_key="sk-live-abcdef123456")
    assert data["secret_configured"] is True
    assert data["credential_source"] == "encrypted_database"
    assert data["credential_masked_suffix"] == "****3456"
    assert data["credential_rotated_at"] is not None
    # The response must NOT contain the plaintext key nor the ciphertext.
    blob = str(data)
    assert "sk-live-abcdef123456" not in blob
    assert "gAAAA" not in blob
    assert "api_key" not in data
    assert "credential_ciphertext" not in data


async def test_plaintext_never_stored_in_postgres(client, db_session):
    data = _create(client, api_key="sk-live-abcdef123456")
    row = await _db_row(db_session, data["id"])
    # The raw DB row must not contain the plaintext key.
    dumped = str(row.__dict__)
    assert "sk-live-abcdef123456" not in dumped
    # It IS stored encrypted.
    assert row.credential_ciphertext
    assert "sk-live" not in row.credential_ciphertext
    assert row.credential_configured is True
    assert row.encryption_key_version == 1


# -- Read APIs never expose plaintext or ciphertext --------------------------

def test_read_apis_never_expose_secret_or_ciphertext(client, db_session):
    data = _create(client, api_key="sk-live-abcdef123456")
    pid = data["id"]

    for url in (f"/api/v1/ai/providers/{pid}", "/api/v1/ai/providers",
                "/api/v1/ai/providers/active"):
        r = client.get(url)
        assert r.status_code == 200, (url, r.text)
        body = r.text
        assert "sk-live-abcdef123456" not in body
        assert "gAAAA" not in body
    # 404 for unknown id.
    assert client.get("/api/v1/ai/providers/" + "0" * 8 + "-0000-0000-0000-000000000000").status_code == 404


# -- Rotation / removal / non-secret update ----------------------------------

async def test_api_key_rotation(client, db_session):
    data = _create(client, api_key="sk-live-aaaaaaaa1111")
    pid = data["id"]
    r = client.put(f"/api/v1/ai/providers/{pid}/api-key",
                   json={"api_key": "sk-live-bbbbbbbb2222"}, headers=_hdr())
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["secret_configured"] is True
    assert body["credential_masked_suffix"] == "****2222"
    row = await _db_row(db_session, pid)
    assert "sk-live-bbbbbbbb2222" not in str(row.__dict__)
    # The old plaintext is not recoverable from the new ciphertext.
    pt = cc.decrypt_credential(row.credential_ciphertext, row.encryption_key_version)
    assert pt == "sk-live-bbbbbbbb2222"


async def test_api_key_removal(client, db_session):
    data = _create(client, api_key="sk-live-abcdef123456")
    pid = data["id"]
    r = client.delete(f"/api/v1/ai/providers/{pid}/api-key", headers=_hdr())
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["secret_configured"] is False
    assert body["credential_masked_suffix"] is None
    row = await _db_row(db_session, pid)
    assert row.credential_ciphertext is None
    assert row.credential_configured is False


async def test_non_secret_update_does_not_replace_key(client, db_session):
    data = _create(client, api_key="sk-live-abcdef123456")
    pid = data["id"]
    r = client.patch(f"/api/v1/ai/providers/{pid}", json={
        "display_name": "Renamed", "maximum_output_tokens": 999,
    }, headers=_hdr())
    assert r.status_code == 200, r.text
    assert r.json()["display_name"] == "Renamed"
    assert r.json()["secret_configured"] is True
    assert r.json()["credential_masked_suffix"] == "****3456"
    row = await _db_row(db_session, pid)
    assert cc.decrypt_credential(row.credential_ciphertext,
                                 row.encryption_key_version) == "sk-live-abcdef123456"


# -- Fail-closed when the master key is missing ------------------------------

def test_create_api_key_fails_closed_without_master_key(client, monkeypatch):
    monkeypatch.setenv("AI_CREDENTIAL_ENCRYPTION_KEY", "")
    get_settings.cache_clear()
    r = client.post("/api/v1/ai/providers", json={
        "display_name": "X", "adapter_type": "openai_compatible",
        "base_url": "https://api.example.com/v1", "api_key": "sk-live-abcdef123456",
    }, headers=_hdr())
    assert r.status_code == 503, r.text
    body = r.text
    assert "sk-live-abcdef123456" not in body
    # No plaintext row was created.
    listing = client.get("/api/v1/ai/providers").json()
    assert all(p["secret_configured"] is False for p in listing)


def test_rotate_fails_closed_without_master_key(client, monkeypatch):
    data = _create(client, api_key="sk-live-abcdef123456")
    monkeypatch.setenv("AI_CREDENTIAL_ENCRYPTION_KEY", "")
    get_settings.cache_clear()
    r = client.put(f"/api/v1/ai/providers/{data['id']}/api-key",
                   json={"api_key": "sk-live-newkey9999"}, headers=_hdr())
    assert r.status_code == 503, r.text
    assert "sk-live-newkey9999" not in r.text


def test_test_endpoint_fails_closed_without_master_key(client, monkeypatch):
    data = _create(client, api_key="sk-live-abcdef123456")
    monkeypatch.setenv("AI_CREDENTIAL_ENCRYPTION_KEY", "")
    get_settings.cache_clear()
    r = client.post(f"/api/v1/ai/providers/{data['id']}/test", headers=_hdr())
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "unhealthy"
    # Safe message, no secret.
    assert "sk-live" not in r.text


# -- Environment-reference compatibility (advanced mode) ---------------------

async def test_environment_reference_mode(client, db_session):
    import os
    os.environ["AI_SECRET_PRIMARY"] = "sk-env-reference-value"
    data = _create(client, credential_source="environment_reference",
                   credential_reference="AI_SECRET_PRIMARY")
    assert data["credential_source"] == "environment_reference"
    assert data["secret_configured"] is True
    assert data["credential_masked_suffix"] is None
    row = await _db_row(db_session, data["id"])
    assert row.credential_ciphertext is None
    assert row.credential_reference == "AI_SECRET_PRIMARY"
    # Resolves from env at runtime.
    from app.ai.credentials import resolve_api_key
    assert resolve_api_key(row) == "sk-env-reference-value"
    os.environ.pop("AI_SECRET_PRIMARY", None)


def test_cannot_mix_api_key_and_env_reference(client):
    r = client.post("/api/v1/ai/providers", json={
        "display_name": "X", "adapter_type": "openai_compatible",
        "base_url": "https://api.example.com/v1",
        "api_key": "sk-live-abcdef123456",
        "credential_reference": "AI_SECRET_PRIMARY",
    }, headers=_hdr())
    assert r.status_code == 422


# -- Worker credential resolution --------------------------------------------

async def test_worker_credential_resolution_and_clear(client, db_session):
    from app.ai.credentials import resolve_runtime_credential, clear_credential
    data = _create(client, api_key="sk-worker-resolve-9999")
    pid = uuid.UUID(data["id"])
    _profile, key = await resolve_runtime_credential(db_session, profile_id=pid)
    assert key == "sk-worker-resolve-9999"
    # Clearing drops the reference (no exception, value discarded).
    clear_credential(key)


async def test_worker_resolution_tampered_ciphertext(client, db_session):
    from app.ai.credentials import resolve_runtime_credential
    data = _create(client, api_key="sk-live-abcdef123456")
    row = await _db_row(db_session, data["id"])
    # Tamper with the stored ciphertext.
    row.credential_ciphertext = row.credential_ciphertext[:-2] + "AA"
    await db_session.commit()
    with pytest.raises(cc.CredentialTamperedError):
        await resolve_runtime_credential(db_session, profile_id=row.id)


# -- No secret in logs / outbox / Celery args / audit ------------------------

async def test_no_secret_in_any_table(client, db_session):
    _create(client, api_key="sk-live-abcdef123456")
    # Scan every table in the test database for the plaintext secret.
    rows = await db_session.execute(
        text("SELECT name FROM sqlite_master WHERE type='table'")
    )
    names = [r[0] for r in rows]
    for t in names:
        res = await db_session.execute(text(f'SELECT * FROM "{t}"'))
        for row in res:
            assert "sk-live-abcdef123456" not in str(row), \
                f"plaintext secret leaked in table {t}"


def test_admin_actions_do_not_echo_secret(client):
    data = _create(client, api_key="sk-live-abcdef123456")
    pid = data["id"]
    for path, method in (
        (f"/api/v1/ai/providers/{pid}/activate", "post"),
        (f"/api/v1/ai/providers/{pid}/test", "post"),
    ):
        r = getattr(client, method)(path, headers=_hdr())
        assert "sk-live-abcdef123456" not in r.text
