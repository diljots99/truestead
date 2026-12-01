"""T012: account-number crypto and number rules (no database)."""

from __future__ import annotations

import os
import uuid

import pytest
from cryptography.exceptions import InvalidTag

from pfm.accounts.domain.numbers import (
    InvalidAccountNumber,
    check_last4,
    last4_of,
    mask,
    normalise_number,
    valid_last4,
)
from pfm.accounts.infrastructure import crypto
from pfm.accounts.infrastructure.crypto import Keyring

TENANT_A, TENANT_B = uuid.uuid4(), uuid.uuid4()
ACCOUNT_1, ACCOUNT_2 = uuid.uuid4(), uuid.uuid4()


def ring(version: int = 1) -> Keyring:
    return Keyring(version, os.urandom(32), os.urandom(32))


def test_round_trip_returns_the_normalised_number_and_never_stores_it_in_the_clear() -> None:
    keys = ring()
    stored = crypto.protect_number(keys, TENANT_A, ACCOUNT_1, "1234 5678-9012")
    assert stored.last4 == "9012" and stored.key_version == 1
    assert b"123456789012" not in stored.ciphertext and b"9012" not in stored.ciphertext
    assert crypto.reveal_number(keys, TENANT_A, ACCOUNT_1, stored.ciphertext) == "123456789012"


def test_a_ciphertext_moved_to_another_account_or_household_fails() -> None:
    keys = ring()
    stored = crypto.protect_number(keys, TENANT_A, ACCOUNT_1, "123456789012")
    with pytest.raises(InvalidTag):
        crypto.reveal_number(keys, TENANT_A, ACCOUNT_2, stored.ciphertext)
    with pytest.raises(InvalidTag):
        crypto.reveal_number(keys, TENANT_B, ACCOUNT_1, stored.ciphertext)


def test_a_tampered_or_wrongly_keyed_ciphertext_fails() -> None:
    keys = ring()
    stored = crypto.protect_number(keys, TENANT_A, ACCOUNT_1, "123456789012")
    flipped = stored.ciphertext[:-1] + bytes([stored.ciphertext[-1] ^ 1])
    with pytest.raises(InvalidTag):
        crypto.reveal_number(keys, TENANT_A, ACCOUNT_1, flipped)
    with pytest.raises(InvalidTag):
        crypto.reveal_number(ring(), TENANT_A, ACCOUNT_1, stored.ciphertext)


def test_each_encryption_is_different_but_the_index_is_stable_within_a_household() -> None:
    keys = ring()
    one = crypto.protect_number(keys, TENANT_A, ACCOUNT_1, "123456789012")
    two = crypto.protect_number(keys, TENANT_A, ACCOUNT_1, "1234-5678-9012")
    assert one.ciphertext != two.ciphertext  # a fresh nonce every time
    assert one.index == two.index  # the same number, however typed
    assert len(one.index) == 64
    assert crypto.blind_index(keys, "123456789012") == one.index
    assert crypto.blind_index(keys, "123456789013") != one.index


def test_the_index_differs_across_households() -> None:
    assert crypto.blind_index(ring(), "123456789012") != crypto.blind_index(ring(), "123456789012")


def test_numbers_are_normalised_and_checked() -> None:
    assert normalise_number(" 1234-5678 9012 ") == "123456789012"
    assert normalise_number("gb82 west 1234 5698 7654 32") == "GB82WEST12345698765432"
    for bad in ["12", "1" * 35, "12*34", "12 34 é"]:
        with pytest.raises(InvalidAccountNumber):
            normalise_number(bad)
    assert last4_of("123456789012") == "9012"
    check_last4("123456789012", "9012")
    check_last4("123456789012", None)
    with pytest.raises(InvalidAccountNumber, match="don't match"):
        check_last4("123456789012", "0000")
    assert valid_last4(" 9012 ") == "9012"
    for bad in ["901", "90123", "90 2", "9é12"]:
        with pytest.raises(InvalidAccountNumber, match="last 4"):
            valid_last4(bad)
    assert mask("9012") == "••9012" and mask(None) is None
