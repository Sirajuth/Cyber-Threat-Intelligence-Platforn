"""AI provider credential encryption unit tests (authenticated encryption)."""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from app.ai import credential_crypto as cc


MASTER = Fernet.generate_key().decode()


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("AI_CREDENTIAL_ENCRYPTION_KEY", MASTER)
    monkeypatch.setenv("AI_CREDENTIAL_ENCRYPTION_KEY_VERSION", "1")
    cc.get_settings.cache_clear()
    yield
    cc.get_settings.cache_clear()


def test_roundtrip_encrypt_decrypt():
    ct, ver = cc.encrypt_credential("sk-live-abcdef123456")
    assert ver == cc.CURRENT_KEY_VERSION
    assert cc.decrypt_credential(ct, ver) == "sk-live-abcdef123456"


def test_ciphertext_is_not_plaintext():
    secret = "sk-live-abcdef123456"
    ct, _ = cc.encrypt_credential(secret)
    assert secret not in ct
    assert ct != secret


def test_ciphertext_is_non_deterministic():
    # Fernet includes a random IV, so encrypting twice yields different tokens.
    a, _ = cc.encrypt_credential("sk-live-abcdef123456")
    b, _ = cc.encrypt_credential("sk-live-abcdef123456")
    assert a != b


def test_tampered_ciphertext_detected():
    ct, ver = cc.encrypt_credential("sk-live-abcdef123456")
    tampered = ct[:-2] + ("AA" if ct[-2:] != "AA" else "BB")
    with pytest.raises(cc.CredentialTamperedError):
        cc.decrypt_credential(tampered, ver)


def test_bitflip_detected():
    import base64
    ct, ver = cc.encrypt_credential("sk-live-abcdef123456")
    raw = bytearray(base64.urlsafe_b64decode(ct.encode()))
    raw[10] ^= 0xFF
    flipped = base64.urlsafe_b64encode(bytes(raw)).decode()
    with pytest.raises(cc.CredentialTamperedError):
        cc.decrypt_credential(flipped, ver)


def test_wrong_master_key_fails(monkeypatch):
    ct, ver = cc.encrypt_credential("sk-live-abcdef123456")
    monkeypatch.setenv("AI_CREDENTIAL_ENCRYPTION_KEY", Fernet.generate_key().decode())
    cc.get_settings.cache_clear()
    with pytest.raises(cc.CredentialTamperedError):
        cc.decrypt_credential(ct, ver)


def test_missing_master_key_fail_closed(monkeypatch):
    monkeypatch.setenv("AI_CREDENTIAL_ENCRYPTION_KEY", "")
    cc.get_settings.cache_clear()
    with pytest.raises(cc.MasterKeyMissingError):
        cc.encrypt_credential("sk-live-abcdef123456")
    # Decryption also fails closed.
    with pytest.raises(cc.MasterKeyMissingError):
        cc.decrypt_credential("gAAAAABrFJ3Kfake", 1)


def test_empty_inputs_rejected():
    with pytest.raises(cc.CredentialEncryptionError):
        cc.encrypt_credential("")
    with pytest.raises(cc.CredentialEncryptionError):
        cc.decrypt_credential("")


def test_masked_suffix_reveals_only_last_four():
    assert cc.masked_suffix("sk-live-abcdef123456") == "****3456"
    # Short secrets reveal nothing.
    assert cc.masked_suffix("short") == "****"
    assert cc.masked_suffix("") == "****"
