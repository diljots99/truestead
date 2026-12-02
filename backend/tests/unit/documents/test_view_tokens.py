"""T080: view tokens are bound to user, household and document and expire after 15 minutes."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest
from django.core import signing

from pfm.audit.application.services import AuditActor
from pfm.documents.application import services, viewing
from pfm.identity.application.membership import Actor

pytestmark = pytest.mark.django_db
ME = Actor(1, "owner", uuid.uuid4())
OTHER = Actor(2, "member", uuid.uuid4())


def doc() -> Any:
    return services.upload(b"%PDF-1.7\nx", "a.pdf", AuditActor("user", "1", "api", "")).document


def test_a_token_works_for_its_user_and_document(household: Any) -> None:
    d = doc()
    viewing.check_token(ME, d.id, viewing.issue_token(ME, d))


def test_wrong_user_wrong_document_and_tampering_are_rejected(household: Any) -> None:
    d, e = (
        doc(),
        services.upload(b"%PDF-1.7\ny", "b.pdf", AuditActor("user", "1", "api", "")).document,
    )
    token = viewing.issue_token(ME, d)
    with pytest.raises(viewing.BadViewToken):
        viewing.check_token(OTHER, d.id, token)
    with pytest.raises(viewing.BadViewToken):
        viewing.check_token(ME, e.id, token)
    with pytest.raises(viewing.BadViewToken):
        viewing.check_token(ME, d.id, token[:-2] + "xx")
    with pytest.raises(viewing.BadViewToken):
        viewing.check_token(ME, d.id, "")


def test_a_token_for_another_household_is_rejected(household: Any, other_household: Any) -> None:
    from pfm.common import tenancy

    d = doc()
    forged = signing.dumps(
        {"u": 1, "d": str(d.id), "t": str(other_household["tenant"].id)}, salt=viewing.SALT
    )
    with pytest.raises(viewing.BadViewToken):
        viewing.check_token(ME, d.id, forged)
    assert tenancy.current_tenant_id() == household["tenant"].id


def test_a_token_expires_after_fifteen_minutes(
    household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    import time

    d = doc()
    token = viewing.issue_token(ME, d)
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 14 * 60)
    viewing.check_token(ME, d.id, token)
    monkeypatch.setattr(time, "time", lambda: real() + 16 * 60)
    with pytest.raises(viewing.BadViewToken):
        viewing.check_token(ME, d.id, token)
    assert dt.timedelta(seconds=900) == dt.timedelta(minutes=15)
