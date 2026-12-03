"""F03 uses `passwords.try_unlock` (issuer hint from the sender or file name)."""

from __future__ import annotations

from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from pfm.documents.application import passwords, services
from pfm.documents.infrastructure.models import DocumentDetail

pytestmark = pytest.mark.django_db
AUDIT = AuditActor("user", "u", "api", "")


def test_try_unlock_records_the_hint_once_and_respects_a_grant(
    household: Any, f09: dict[str, bytes]
) -> None:
    from pfm.identity.application.membership import actor_for

    plain = services.upload(f09["receipt_en.pdf"], "r.pdf", AUDIT).document
    assert passwords.try_unlock(plain, AUDIT, "Bank", "bank_statement") is True
    locked = services.upload(f09["locked.pdf"], "l.pdf", AUDIT).document
    assert passwords.try_unlock(locked, AUDIT, None, None) is False  # nothing to record
    assert passwords.try_unlock(locked, AUDIT, "Some Bank", None) is False
    detail = DocumentDetail.objects.get(document=locked)
    assert detail.issuer_key and not detail.doc_type
    assert passwords.try_unlock(locked, AUDIT, None, "bank_statement") is False
    assert DocumentDetail.objects.get(document=locked).doc_type == "bank_statement"
    assert passwords.try_unlock(locked, AUDIT, "Other Bank", "card_statement") is False  # kept
    detail = DocumentDetail.objects.get(document=locked)
    assert detail.doc_type == "bank_statement"
    actor = actor_for(household["owner"].pk)
    passwords.unlock(actor, AUDIT, locked.id, "test-password-only")
    assert passwords.try_unlock(locked, AUDIT, None, None) is True  # the grant is still live
