"""Small per-household field encryption for stored identifiers (Principle X).

Keys are derived (HKDF-SHA256) from the deployment master key, the household id and a purpose
string, so a value sealed for one household or purpose cannot be opened for another. Values are
AES-256-GCM sealed; the blind index is a keyed HMAC so a stored value can be looked up without
being decrypted.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings

from pfm.common.tenancy import current_tenant_id

_NONCE = 12


def _master() -> bytes:
    raw = str(settings.DOCUMENT_MASTER_KEY or "")
    if not raw:
        raise RuntimeError("DOCUMENT_MASTER_KEY is not set")
    return base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))


def _key(purpose: str) -> bytes:
    tenant = current_tenant_id()
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=tenant.bytes,
        info=f"fieldcrypt:{purpose}".encode(),
    ).derive(_master())


def seal(purpose: str, text: str) -> bytes:
    nonce = os.urandom(_NONCE)
    aad = current_tenant_id().bytes + purpose.encode()
    return nonce + AESGCM(_key(purpose)).encrypt(nonce, text.encode(), aad)


def unseal(purpose: str, blob: bytes) -> str:
    aad = current_tenant_id().bytes + purpose.encode()
    return AESGCM(_key(purpose)).decrypt(bytes(blob[:_NONCE]), bytes(blob[_NONCE:]), aad).decode()


def blind_index(purpose: str, value: str) -> bytes:
    normal = "".join(value.split()).upper()
    return hmac.new(_key(f"index:{purpose}"), normal.encode(), hashlib.sha256).digest()


def mask(value: str, keep: int = 4) -> str:
    """Show only the last few characters: '******1234'."""
    tail = value[-keep:] if len(value) > keep else ""
    return "*" * max(len(value) - len(tail), 3) + tail
