"""Field-level protection for folios, demat ids, PRAN, UAN and wallet addresses (R18, FR-031).

Same scheme as F02's account numbers (AES-256-GCM, the household and holding as associated data,
a keyed blind index) with its own keyring, so the two modules stay independent.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import uuid
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.db import transaction

from pfm.common.tenancy import current_tenant_id
from pfm.documents.application import keys
from pfm.investments.infrastructure.models import InvestmentKeyring

NONCE_BYTES = 12
DATA_PURPOSE = "investment-identifier-data-key"
INDEX_PURPOSE = "investment-identifier-index-key"


@dataclass(frozen=True)
class Keyring:
    version: int
    data_key: bytes
    index_key: bytes


@dataclass(frozen=True)
class ProtectedIdentifier:
    ciphertext: bytes
    index: str
    key_version: int
    last4: str


def normalise(raw: str) -> str:
    """Upper case with spaces and hyphens removed; slashes stay (a folio is `1234567/89`)."""
    cleaned = "".join(ch for ch in raw.strip().upper() if ch not in " -")
    if not cleaned or not cleaned.isascii() or not cleaned.replace("/", "").isalnum():
        raise ValueError("An identifier has only letters, digits and slashes.")
    if len(cleaned) < 4:
        raise ValueError("An identifier has at least four characters.")
    return cleaned


def load_keyring(version: int | None = None) -> Keyring:
    with transaction.atomic():
        qs = InvestmentKeyring.objects.order_by("-version")
        row = qs.filter(version=version).first() if version is not None else qs.first()
        if row is None:
            if version is not None:
                raise LookupError(f"No identifier key version {version} for this household.")
            row = InvestmentKeyring.objects.create(
                version=1,
                wrapped_data_key=keys.wrap(keys.new_secret_key(), DATA_PURPOSE),
                wrapped_index_key=keys.wrap(keys.new_secret_key(), INDEX_PURPOSE),
            )
        return Keyring(
            row.version,
            keys.unwrap(bytes(row.wrapped_data_key), DATA_PURPOSE),
            keys.unwrap(bytes(row.wrapped_index_key), INDEX_PURPOSE),
        )


def _aad(holding_id: uuid.UUID) -> bytes:
    return current_tenant_id().bytes + holding_id.bytes


def blind_index(keyring: Keyring, normalised: str) -> str:
    return hmac.new(keyring.index_key, normalised.encode(), hashlib.sha256).hexdigest()


def protect(keyring: Keyring, holding_id: uuid.UUID, raw: str) -> ProtectedIdentifier:
    value = normalise(raw)
    nonce = os.urandom(NONCE_BYTES)
    sealed = nonce + AESGCM(keyring.data_key).encrypt(nonce, value.encode(), _aad(holding_id))
    return ProtectedIdentifier(sealed, blind_index(keyring, value), keyring.version, value[-4:])


def reveal(keyring: Keyring, holding_id: uuid.UUID, ciphertext: bytes) -> str:
    plain = AESGCM(keyring.data_key).decrypt(
        ciphertext[:NONCE_BYTES], ciphertext[NONCE_BYTES:], _aad(holding_id)
    )
    return plain.decode()
