"""Unit tests for content sniffing and envelope encryption (research R12)."""

from __future__ import annotations

import uuid

import pytest
from cryptography.exceptions import InvalidTag
from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings

from pfm.documents.domain.sniff import sniff_media_type
from pfm.documents.infrastructure import crypto

PDF = b"%PDF-1.7\n%..."
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF"
PNG = b"\x89PNG\r\n\x1a\n\x00\x00"
HEIC = b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00"


def test_sniffing_reads_the_bytes_not_the_name() -> None:
    assert sniff_media_type(PDF) == "application/pdf"
    assert sniff_media_type(JPEG) == "image/jpeg"
    assert sniff_media_type(PNG) == "image/png"
    assert sniff_media_type(HEIC) == "image/heic"
    assert sniff_media_type(b"\x00\x00\x00\x18ftypmif1\x00\x00\x00\x00") == "image/heic"


@pytest.mark.parametrize(
    "head",
    [
        b"",
        b"MZ\x90\x00",
        b"<html>",
        b"GIF89a",
        b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00",
        b"%PDF",
    ],
)
def test_other_files_are_not_recognised(head: bytes) -> None:
    assert sniff_media_type(head) is None


def test_seal_round_trip_and_binding() -> None:
    key = crypto.random_key()
    sealed = crypto.seal(key, b"receipt", b"tenant-a")
    assert crypto.open_sealed(key, sealed, b"tenant-a") == b"receipt"
    assert sealed != crypto.seal(key, b"receipt", b"tenant-a")  # fresh nonce every time
    with pytest.raises(InvalidTag):
        crypto.open_sealed(key, sealed, b"tenant-b")  # bound to its context
    tampered = sealed[:-1] + bytes([sealed[-1] ^ 1])
    with pytest.raises(InvalidTag):
        crypto.open_sealed(key, tampered, b"tenant-a")


def test_each_household_has_its_own_key() -> None:
    a, b = uuid.uuid4(), uuid.uuid4()
    assert crypto.tenant_kek(a) == crypto.tenant_kek(a)
    assert crypto.tenant_kek(a) != crypto.tenant_kek(b)
    assert len(crypto.tenant_kek(a)) == 32


def test_master_key_configuration() -> None:
    good = "A" * 43  # 32 bytes, urlsafe base64 without padding
    with override_settings(DOCUMENT_MASTER_KEY=good):
        assert len(crypto.master_key()) == 32
    with override_settings(DOCUMENT_MASTER_KEY="AAAA"), pytest.raises(ImproperlyConfigured):
        crypto.master_key()
    with override_settings(DOCUMENT_MASTER_KEY="", DEBUG=True):
        assert len(crypto.master_key()) == 32
    with (
        override_settings(DOCUMENT_MASTER_KEY="", DEBUG=False),
        pytest.raises(ImproperlyConfigured),
    ):
        crypto.master_key()
