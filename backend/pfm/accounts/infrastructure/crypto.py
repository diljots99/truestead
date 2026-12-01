"""Field-level protection for account numbers (research R4, Principle X).

- The number is encrypted with AES-256-GCM. The associated data is the household id and the
  account id, so a ciphertext copied to another account or household fails to decrypt.
- A keyed blind index (HMAC-SHA256) lets the app find "the same number" without decrypting any.
  Account numbers have little entropy, so a plain hash could be brute-forced; the keyed hash
  cannot be searched without the household's secret index key.
- Each household has a keyring: a data key and an index key, stored only wrapped by the household's
  key-encryption key (through the documents module's key-wrapping function).
"""

from __future__ import annotations

import hashlib
import hmac
import os
import uuid
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.db import transaction

from pfm.accounts.domain.numbers import last4_of, normalise_number
from pfm.accounts.infrastructure.models import AccountKeyring
from pfm.common.tenancy import current_tenant_id
from pfm.documents.application import keys

NONCE_BYTES = 12
DATA_PURPOSE = "account-number-data-key"
INDEX_PURPOSE = "account-number-index-key"


@dataclass(frozen=True)
class Keyring:
    version: int
    data_key: bytes
    index_key: bytes


@dataclass(frozen=True)
class ProtectedNumber:
    ciphertext: bytes
    index: str  # hex HMAC-SHA256
    key_version: int
    last4: str


def load_keyring(version: int | None = None) -> Keyring:
    """The household's keyring: the given version, or the newest (created on first use)."""
    with transaction.atomic():
        qs = AccountKeyring.objects.order_by("-version")
        row = qs.filter(version=version).first() if version is not None else qs.first()
        if row is None:
            if version is not None:
                raise LookupError(f"No account-number key version {version} for this household.")
            row = AccountKeyring.objects.create(
                version=1,
                wrapped_data_key=keys.wrap(keys.new_secret_key(), DATA_PURPOSE),
                wrapped_index_key=keys.wrap(keys.new_secret_key(), INDEX_PURPOSE),
            )
        return Keyring(
            version=row.version,
            data_key=keys.unwrap(bytes(row.wrapped_data_key), DATA_PURPOSE),
            index_key=keys.unwrap(bytes(row.wrapped_index_key), INDEX_PURPOSE),
        )


def _aad(tenant_id: uuid.UUID, account_id: uuid.UUID) -> bytes:
    return tenant_id.bytes + account_id.bytes


def blind_index(keyring: Keyring, normalised: str) -> str:
    return hmac.new(keyring.index_key, normalised.encode(), hashlib.sha256).hexdigest()


def protect_number(
    keyring: Keyring, tenant_id: uuid.UUID, account_id: uuid.UUID, number: str
) -> ProtectedNumber:
    """Encrypt a number for storage and compute its index and last four."""
    normalised = normalise_number(number)
    nonce = os.urandom(NONCE_BYTES)
    sealed = nonce + AESGCM(keyring.data_key).encrypt(
        nonce, normalised.encode(), _aad(tenant_id, account_id)
    )
    return ProtectedNumber(
        sealed, blind_index(keyring, normalised), keyring.version, last4_of(normalised)
    )


def reveal_number(
    keyring: Keyring, tenant_id: uuid.UUID, account_id: uuid.UUID, ciphertext: bytes
) -> str:
    """Decrypt a stored number. Fails if it was moved or altered."""
    plain = AESGCM(keyring.data_key).decrypt(
        ciphertext[:NONCE_BYTES], ciphertext[NONCE_BYTES:], _aad(tenant_id, account_id)
    )
    return plain.decode()


def current_tenant() -> uuid.UUID:
    return current_tenant_id()
