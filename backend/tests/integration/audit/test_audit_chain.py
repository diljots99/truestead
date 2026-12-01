"""T017: the audit log is written in the same transaction, gap-free, append-only and verifiable."""

from __future__ import annotations

from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError, connection, transaction

from pfm.audit.application import services
from pfm.audit.application.services import SYSTEM, AuditActor, mask, record_audit, verify_chain
from pfm.audit.infrastructure.models import AuditRecord

pytestmark = pytest.mark.django_db
ACTOR = AuditActor("user", "7", "web", "req-1")


def test_records_chain_with_gap_free_sequence(household: Any) -> None:
    a = record_audit(ACTOR, "create", "ledger_account", "a1", after={"name": "HDFC"})
    b = record_audit(SYSTEM, "post", "journal_entry", "e1")
    assert (a.sequence, b.sequence) == (1, 2)
    assert a.prev_hash == services.GENESIS and b.prev_hash == a.hash
    assert verify_chain() == (True, 2, None)
    assert [r.action for r in services.history("ledger_account", "a1")] == ["create"]


def test_written_in_the_callers_transaction(household: Any) -> None:
    with pytest.raises(RuntimeError), transaction.atomic():
        record_audit(ACTOR, "create", "x", "1")
        raise RuntimeError("roll back")
    assert AuditRecord.objects.count() == 0


@pytest.mark.parametrize(
    "sql", ["UPDATE audit_record SET action = 'x'", "DELETE FROM audit_record"]
)
def test_update_and_delete_are_rejected(household: Any, sql: str) -> None:
    record_audit(ACTOR, "create", "x", "1")
    with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(sql)


def test_verification_detects_a_tampered_row(household: Any) -> None:
    record_audit(ACTOR, "create", "x", "1")
    rec = record_audit(ACTOR, "update", "x", "1")
    rec.action = "tampered"  # in memory, as if the stored row had been altered
    original = AuditRecord.objects.order_by

    class Tampered:
        def iterator(self) -> Any:
            return iter([AuditRecord.objects.get(sequence=1), rec])

    AuditRecord.objects.order_by = lambda *a, **k: Tampered()  # type: ignore[method-assign]
    try:
        assert verify_chain() == (False, 2, 2)
    finally:
        AuditRecord.objects.order_by = original  # type: ignore[method-assign]


def test_verification_detects_a_broken_link(household: Any) -> None:
    first = record_audit(ACTOR, "create", "x", "1")
    second = record_audit(ACTOR, "update", "x", "1")
    second.prev_hash = "f" * 64
    original = AuditRecord.objects.order_by

    class Broken:
        def iterator(self) -> Any:
            return iter([first, second])

    AuditRecord.objects.order_by = lambda *a, **k: Broken()  # type: ignore[method-assign]
    try:
        assert verify_chain() == (False, 2, 2)
    finally:
        AuditRecord.objects.order_by = original  # type: ignore[method-assign]


def test_identifiers_are_masked() -> None:
    masked = mask(
        {
            "account_number": "123456789012",
            "note": "card 4111111111111111 PAN ABCDE1234F",
            "items": ["acct 998877665544"],
            "n": 5,
            "entry": "reversal of 01a23067-ebb1-7982-842a-142300a88193",
        }
    )
    assert masked["entry"] == "reversal of 01a23067-ebb1-7982-842a-142300a88193"
    assert masked["account_number"] == "***"
    assert "1111111111111111" not in masked["note"] and masked["note"].endswith("*****####*")
    assert masked["items"] == ["acct ********5544"]
    assert masked["n"] == 5


def test_verify_command_reports_intact_chains(
    household: Any, other_household: Any, as_owner_role: None
) -> None:
    record_audit(ACTOR, "create", "x", "1")
    out = StringIO()
    call_command("audit_verify_chain", stdout=out)
    assert "All audit chains intact" in out.getvalue()


def test_verify_command_fails_on_a_broken_chain(
    household: Any, monkeypatch: Any, as_owner_role: None
) -> None:
    from pfm.audit.infrastructure.management.commands import audit_verify_chain as cmd

    monkeypatch.setattr(cmd, "verify_chain", lambda: (False, 3, 2))
    with pytest.raises(CommandError):
        call_command("audit_verify_chain", stdout=StringIO(), stderr=StringIO())
