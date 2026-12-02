"""Public key-wrapping service for other modules (F02 account numbers use it).

Secrets are wrapped by the household's key-encryption key and bound to a `purpose` string, so
a wrapped value can't be replayed for another household or another purpose.
"""

from __future__ import annotations

import uuid

from pfm.common.tenancy import current_tenant_id
from pfm.documents.infrastructure import crypto


def _context(tenant_id: uuid.UUID, purpose: str) -> bytes:
    return tenant_id.bytes + purpose.encode()


def new_secret_key() -> bytes:
    """A fresh random 256-bit key for the caller to use and then keep only wrapped."""
    return crypto.random_key()


def wrap(secret: bytes, purpose: str) -> bytes:
    tenant_id = current_tenant_id()
    return crypto.seal(crypto.tenant_kek(tenant_id), secret, _context(tenant_id, purpose))


def unwrap(wrapped: bytes, purpose: str) -> bytes:
    tenant_id = current_tenant_id()
    return crypto.open_sealed(crypto.tenant_kek(tenant_id), wrapped, _context(tenant_id, purpose))


def search_key(tenant_id: uuid.UUID | None = None) -> bytes:
    """The household's search key (derived, never stored)."""
    return crypto.search_key(tenant_id or current_tenant_id())


def blind_token(tenant_id: uuid.UUID, token: str) -> str:
    return crypto.blind_token(tenant_id, token)
