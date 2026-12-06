"""Authenticated encryption for provider API keys at rest (AI Provider Config).

Uses Fernet from the established ``cryptography`` library — AES-128-CBC for
confidentiality plus HMAC-SHA256 for integrity (authenticated encryption). This is
NOT custom cryptography: Fernet provides tamper detection out of the box, so any
modification of the ciphertext (or a bit-flip) causes decryption to fail.

Master key management:
    * The single server-side master key comes from the environment variable
      ``AI_CREDENTIAL_ENCRYPTION_KEY`` (a URL-safe base64 32-byte key).
    * Generate one with:
          python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    * Losing this key makes every encrypted provider credential unrecoverable.
    * ``AI_CREDENTIAL_ENCRYPTION_KEY_VERSION`` records which master key encrypted a
      value, enabling future master-key rotation without re-encrypting all rows.

Fail-closed: if the master key is missing, encryption and decryption both raise
``CredentialEncryptionError`` — the caller must never silently fall back to
plaintext storage. The resolved plaintext is never logged or returned through any
API.
"""

from __future__ import annotations

import base64
import binascii

import structlog
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from app.config import get_settings

logger = structlog.get_logger(__name__)

# Current encryption key version. Bump when rotating the master key and re-encrypt.
CURRENT_KEY_VERSION = 1


class CredentialEncryptionError(RuntimeError):
    """Raised when encryption/decryption cannot proceed (missing key, tampering)."""


class MasterKeyMissingError(CredentialEncryptionError):
    """Raised when AI_CREDENTIAL_ENCRYPTION_KEY is not configured (fail closed)."""


class CredentialTamperedError(CredentialEncryptionError):
    """Raised when ciphertext fails authentication (wrong key or tampered)."""


def _fernet_from_secret(secret: str, *, salt: bytes = b"cti-ai-credential-v1") -> Fernet:
    """Derive a Fernet key from an operator-provided secret.

    Accepts either a raw ``Fernet.generate_key()`` value (URL-safe base64, 32
    bytes) or an arbitrary high-entropy passphrase. A passphrase is stretched
    through PBKDF2-HMAC-SHA256 into a valid Fernet key so operators are not
    forced to pre-compute a specific encoding. High-entropy input is required;
    this is a convenience for the documented generate command.
    """
    try:
        # Preferred: the value is already a valid Fernet key.
        return Fernet(secret.encode("utf-8"))
    except (ValueError, binascii.Error):
        pass
    # Fallback: stretch an arbitrary secret into a Fernet key via PBKDF2.
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=480_000)
    derived = base64.urlsafe_b64encode(kdf.derive(secret.encode("utf-8")))
    return Fernet(derived)


def master_key_configured() -> bool:
    """Return whether the master encryption key is configured (non-empty)."""
    return bool(get_settings().ai_credential_encryption_key)


def _require_fernet() -> Fernet:
    """Return a Fernet instance, or raise MasterKeyMissingError (fail closed)."""
    secret = get_settings().ai_credential_encryption_key
    if not secret:
        raise MasterKeyMissingError(
            "AI_CREDENTIAL_ENCRYPTION_KEY is not configured; cannot "
            "encrypt/decrypt provider credentials (fail closed)"
        )
    return _fernet_from_secret(secret)


def encrypt_credential(plaintext: str) -> tuple[str, int]:
    """Encrypt a provider API key at rest.

    Returns ``(ciphertext, key_version)``. The ciphertext is opaque, URL-safe
    base64 and includes an HMAC so tampering is detected on decrypt.
    """
    if not plaintext:
        raise CredentialEncryptionError("Cannot encrypt an empty credential")
    f = _require_fernet()
    token = f.encrypt(plaintext.encode("utf-8")).decode("utf-8")
    return token, CURRENT_KEY_VERSION


def decrypt_credential(ciphertext: str, key_version: int | None = None) -> str:
    """Decrypt a stored provider API key.

    Raises ``CredentialTamperedError`` if the ciphertext fails authentication
    (wrong master key or tampered value); ``MasterKeyMissingError`` if no key.
    """
    if not ciphertext:
        raise CredentialEncryptionError("Cannot decrypt an empty ciphertext")
    f = _require_fernet()
    try:
        return f.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        # Wrong key or tampered ciphertext: both surface as InvalidToken.
        raise CredentialTamperedError(
            "Provider credential failed authentication (wrong master key or tampered ciphertext)"
        ) from exc


def masked_suffix(plaintext: str) -> str:
    """Return a non-sensitive masked suffix, e.g. ``****abcd`` (last 4 chars).

    Only the final four characters are exposed. For secrets shorter than eight
    characters nothing is revealed (returns ``****``) so a short key cannot be
    substantially reconstructed from the masked form.
    """
    trimmed = (plaintext or "").strip()
    if len(trimmed) < 8:
        return "****"
    return f"****{trimmed[-4:]}"
