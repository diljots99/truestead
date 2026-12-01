"""Envelope encryption (research R12, Principle X).

A per-household key-encryption key (KEK) is derived from the master key held outside the
database. Each file gets a random data key (AES-256-GCM) that is stored only wrapped by the KEK.
Other modules wrap their own per-household secrets through `pfm.documents.application.keys`.
"""

from __future__ import annotations

import base64
import os
import uuid

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

NONCE_BYTES = 12


def master_key() -> bytes:
    """32 bytes from DOCUMENT_MASTER_KEY (urlsafe base64). Required outside development."""
    raw = settings.DOCUMENT_MASTER_KEY
    if raw:
        key = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
        if len(key) != 32:
            raise ImproperlyConfigured("DOCUMENT_MASTER_KEY must decode to exactly 32 bytes.")
        return key
    if not settings.DEBUG:
        raise ImproperlyConfigured("DOCUMENT_MASTER_KEY is required when DEBUG is off.")
    return HKDF(hashes.SHA256(), 32, None, b"truestead-dev-master").derive(
        settings.SECRET_KEY.encode()
    )


def tenant_kek(tenant_id: uuid.UUID) -> bytes:
    return HKDF(hashes.SHA256(), 32, tenant_id.bytes, b"truestead-document-kek").derive(
        master_key()
    )


def seal(key: bytes, plaintext: bytes, associated: bytes) -> bytes:
    """nonce || AES-256-GCM ciphertext+tag, bound to `associated`."""
    nonce = os.urandom(NONCE_BYTES)
    return nonce + AESGCM(key).encrypt(nonce, plaintext, associated)


def open_sealed(key: bytes, sealed: bytes, associated: bytes) -> bytes:
    return AESGCM(key).decrypt(sealed[:NONCE_BYTES], sealed[NONCE_BYTES:], associated)


def random_key() -> bytes:
    return AESGCM.generate_key(bit_length=256)
