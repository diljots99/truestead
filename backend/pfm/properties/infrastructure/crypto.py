"""Encrypted identifiers (T015): AES-256-GCM ciphertext, a masked tail and a blind index.

Keys are derived per household from one secret (`PROPERTY_FIELD_KEY`) with HKDF, so one household's
ciphertext cannot be opened with another's key. The blind index is an HMAC-SHA256 of the
normalised value, used only to look a value up (for example a UPI ID in rent matching).
"""

from __future__ import annotations

import hashlib
import hmac
import os
import uuid
from dataclasses import dataclass

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings

NONCE_BYTES = 12


class CryptoError(ValueError):
    pass


@dataclass(frozen=True)
class Sealed:
    ciphertext: bytes
    last4: str
    blind: str


def _master() -> bytes:
    secret = getattr(settings, "PROPERTY_FIELD_KEY", "") or os.environ.get("PROPERTY_FIELD_KEY", "")
    if not secret:
        secret = settings.SECRET_KEY
    return str(secret).encode()


def _key(tenant_id: uuid.UUID, purpose: bytes) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(), length=32, salt=tenant_id.bytes, info=b"property:" + purpose
    ).derive(_master())


def normalise(value: str) -> str:
    return "".join(value.split()).lower()


def blind_index(tenant_id: uuid.UUID, value: str) -> str:
    key = _key(tenant_id, b"blind")
    return hmac.new(key, normalise(value).encode(), hashlib.sha256).hexdigest()


def encrypt(tenant_id: uuid.UUID, value: str) -> bytes:
    nonce = os.urandom(NONCE_BYTES)
    aes = AESGCM(_key(tenant_id, b"field"))
    return nonce + aes.encrypt(nonce, value.encode(), tenant_id.bytes)


def decrypt(tenant_id: uuid.UUID, ciphertext: bytes) -> str:
    if len(ciphertext) <= NONCE_BYTES:
        raise CryptoError("The stored value is not readable")
    nonce, body = ciphertext[:NONCE_BYTES], ciphertext[NONCE_BYTES:]
    try:
        return AESGCM(_key(tenant_id, b"field")).decrypt(nonce, body, tenant_id.bytes).decode()
    except Exception as exc:  # InvalidTag and friends: never echo details
        raise CryptoError("The stored value is not readable") from exc


def seal(tenant_id: uuid.UUID, value: str) -> Sealed:
    compact = "".join(value.split())
    return Sealed(encrypt(tenant_id, value), compact[-4:], blind_index(tenant_id, value))


def mask(last4: str | None) -> str | None:
    """How an identifier is shown: stars and the last four characters."""
    if not last4:
        return None
    return "••••" + last4
