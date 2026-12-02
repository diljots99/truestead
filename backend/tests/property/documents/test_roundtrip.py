"""T030: byte-for-byte round trip, one active copy per fingerprint, no merging of near-misses."""

from __future__ import annotations

from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pfm.audit.application.services import AuditActor
from pfm.documents.application import services
from pfm.documents.infrastructure import crypto
from pfm.documents.infrastructure.models import Document

pytestmark = [pytest.mark.django_db, pytest.mark.property]
AUDIT = AuditActor("user", "1", "api", "")
SETTINGS = settings(
    max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)


@given(body=st.binary(max_size=2000))
@SETTINGS
def test_seal_then_open_returns_the_input(body: bytes) -> None:
    key = crypto.random_key()
    assert crypto.open_sealed(key, crypto.seal(key, body, b"aad"), b"aad") == body


@given(body=st.binary(min_size=1, max_size=1500))
@SETTINGS
def test_upload_round_trip_and_single_active_copy(household: Any, body: bytes) -> None:
    data = b"%PDF-1.7\n" + body
    first = services.upload(data, "a.pdf", AUDIT)
    second = services.upload(data, "b.pdf", AUDIT)
    assert services.read(first.document) == data
    assert second.deduplicated and second.document.id == first.document.id
    assert Document.objects.filter(sha256=first.document.sha256, lifecycle="active").count() == 1


@given(body=st.binary(min_size=1, max_size=1500), position=st.integers(min_value=0))
@SETTINGS
def test_inputs_differing_by_one_byte_never_merge(
    household: Any, body: bytes, position: int
) -> None:
    a = b"%PDF-1.7\n" + body
    i = position % len(body)
    b = a[: 9 + i] + bytes([(a[9 + i] + 1) % 256]) + a[10 + i :]
    first = services.upload(a, "a.pdf", AUDIT)
    second = services.upload(b, "b.pdf", AUDIT)
    # (examples share one database, so either may repeat an earlier example)
    assert second.document.id != first.document.id
    assert second.document.sha256 != first.document.sha256
    assert services.read(second.document) == b
