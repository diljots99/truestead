"""T110: after a heavy delete every link is `document_deleted`; restore returns them all."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pfm.audit.application.services import AuditActor
from pfm.documents.application import bin as vault_bin
from pfm.documents.application import services
from pfm.documents.infrastructure.models import DocumentLink
from pfm.identity.application.membership import actor_for

pytestmark = [pytest.mark.django_db, pytest.mark.property]
AUDIT = AuditActor("user", "1", "api", "")


@given(
    kinds=st.lists(
        st.sampled_from(["journal_entry", "statement", "person"]), min_size=1, max_size=6
    )
)
@settings(
    max_examples=25, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
def test_delete_then_restore_round_trips_every_link(household: Any, kinds: list[str]) -> None:
    owner = actor_for(household["owner"].pk)
    document = services.upload(b"heavy " + uuid.uuid4().hex.encode(), "a.txt", AUDIT).document
    for kind in kinds:
        DocumentLink.objects.create(
            document=document, target_type=kind, target_id=uuid.uuid4(), created_by="1"
        )
    token = vault_bin.deletion_impact(owner, document.id)["impact_token"]
    vault_bin.delete(owner, AUDIT, document.id, recent_reauth=True, confirm_token=token)
    states = set(DocumentLink.objects.filter(document=document).values_list("state", flat=True))
    assert states == {"document_deleted"}
    assert all(
        link.marker_sha256 == document.sha256
        for link in DocumentLink.objects.filter(document=document)
    )
    vault_bin.restore(owner, AUDIT, document.id)
    assert set(DocumentLink.objects.filter(document=document).values_list("state", flat=True)) == {
        "active"
    }
