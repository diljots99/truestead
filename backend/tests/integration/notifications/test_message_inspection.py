"""T140 (SC-006): nothing sensitive in what was sent, in the inbox or in stored previews.
T144: no log line or audit record carries a consumer number, address, chat id or reference."""

from __future__ import annotations

import logging
import re

import pytest

from pfm.audit.infrastructure.models import AuditRecord
from pfm.notifications.application import dispatch
from pfm.notifications.infrastructure.models import DeliveryAttempt, Notification
from tests.integration.notifications.conftest import at, call, set_now
from tests.integration.notifications.test_delivery import enable_email
from tests.integration.obligations.conftest import new_obligation

pytestmark = pytest.mark.django_db
CONSUMER = "123456789012"
CHAT = "998877665544"


def test_sent_messages_and_logs_carry_no_identifiers(
    owner_client, folks, member_id, fakes, caplog
) -> None:
    caplog.set_level(logging.DEBUG)
    enable_email(owner_client, member_id)
    new_obligation(owner_client, folks, payee=f"Power {CONSUMER}", consumer_number=CONSUMER)
    call(owner_client, "patch", "/me/channels/telegram", {"address": CHAT})
    set_now(at("2026-12-03", 4, 30))
    dispatch.dispatch_due(at("2026-12-03", 4, 30))
    texts = list(fakes["email"].bodies) + list(Notification.objects.values_list("body", flat=True))
    previews = [p for p in DeliveryAttempt.objects.values_list("rendered_preview", flat=True) if p]
    assert texts and previews
    for text in [*texts, *previews]:
        assert CONSUMER not in text and CHAT not in text
        assert not re.search(r"\d{9,}", text)
    logged = " ".join(r.getMessage() for r in caplog.records)
    audited = " ".join(str(a.before) + str(a.after) for a in AuditRecord.objects.all())
    for blob in (logged, audited):
        assert CONSUMER not in blob and CHAT not in blob
