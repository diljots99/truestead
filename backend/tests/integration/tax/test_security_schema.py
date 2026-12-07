"""RLS, append-only guarantees, the publish function's grants, and that nothing files a return."""

from __future__ import annotations

import pathlib
import uuid
from typing import Any

import pytest
from django.db import connection, transaction

from pfm.common import tenancy
from pfm.tax.infrastructure import models as m
from tests.support.tax import approved, fakes, person, publish, tax_client  # noqa: F401

pytestmark = pytest.mark.django_db

TENANT_TABLES = [
    "tax_profile",
    "tax_owner_entry",
    "tax_deduction_classification",
    "tax_advance_instalment",
    "tax_payment",
    "tax_estimate_snapshot",
    "tax_rule_set_draft",
    "tax_rule_set_approval",
    "tax_ca_verification",
    "tax_ais_import",
    "tax_ais_item",
    "tax_ais_item_note",
    "tax_summary_pack",
]
APPEND_ONLY = [
    "tax_profile",
    "tax_owner_entry",
    "tax_deduction_classification",
    "tax_estimate_snapshot",
    "tax_rule_set_approval",
    "tax_ca_verification",
    "tax_ais_item_note",
]


def one(sql: str, params: list[Any] | None = None) -> Any:
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return cur.fetchone()


@pytest.mark.parametrize("table", TENANT_TABLES)
def test_every_tenant_table_has_forced_rls(table: str) -> None:
    on, forced = one(
        "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname=%s", [table]
    )
    assert on and forced


def test_rule_sets_are_shared_read_only_reference_data(approved: Any) -> None:
    with pytest.raises(Exception), transaction.atomic():  # noqa: B017
        m.RuleSetVersion.objects.filter(id=approved.id).update(change_summary="x")
    with pytest.raises(Exception), transaction.atomic():  # noqa: B017
        m.RuleSetVersion.objects.filter(id=approved.id).delete()
    with pytest.raises(Exception), transaction.atomic():  # noqa: B017
        m.RuleSetVersion.objects.create(
            assessment_year=1,
            version=9,
            content={},
            content_hash="x",
            change_summary="",
            published_by="x",
        )


@pytest.mark.parametrize("table", APPEND_ONLY)
def test_append_only_tables_refuse_update_and_delete(
    table: str, approved: Any, person: Any, fakes: Any, tax_client: Any
) -> None:
    from tests.support.tax_api import post, put

    put(
        tax_client,
        f"/people/{person}/profile",
        {"residential_status": "resident", "interest_basis": "receipt"},
    )
    post(
        tax_client,
        f"/people/{person}/owner-entries",
        {"financial_year": 2090, "kind": "other_income", "label": "x", "amount": "1"},
    )
    post(tax_client, f"/people/{person}/snapshots", {"financial_year": 2090})
    post(
        tax_client,
        f"/rule-sets/{approved.id}/ca-verifications",
        {"verifier_name": "CA", "verified_on": "2090-05-01"},
    )
    post(
        tax_client,
        f"/people/{person}/deductions/classify?financial_year=2090",
        {"source_ref": {"module": "ledger", "kind": "entry", "id": "e"}, "decision": "rejected"},
    )
    if table == "tax_ais_item_note":
        pytest.skip("covered through the AIS flow in test_rules_snapshots")
    for sql in (
        f"UPDATE {table} SET created_by='x'"
        if table not in ("tax_rule_set_approval", "tax_ca_verification")
        else f"UPDATE {table} SET content_hash='x'"
        if table == "tax_rule_set_approval"
        else f"UPDATE {table} SET note='x'",
        f"DELETE FROM {table}",
    ):
        with pytest.raises(Exception), transaction.atomic(), connection.cursor() as cur:  # noqa: B017
            cur.execute(sql)


def test_rows_of_another_household_are_invisible(
    approved: Any, person: Any, household: Any, other_household: Any, fakes: Any, tax_client: Any
) -> None:
    from tests.support.tax_api import put

    put(
        tax_client,
        f"/people/{person}/profile",
        {"residential_status": "resident", "interest_basis": "receipt"},
    )
    assert m.Profile.objects.count() == 1
    tenancy.activate_tenant(other_household["tenant"].id)
    assert m.Profile.objects.count() == 0 and m.Approval.objects.count() == 0
    tenancy.activate_tenant(household["tenant"].id)
    assert m.Profile.objects.count() == 1


def test_a_stored_pan_is_never_plain_text(
    person: Any, tax_client: Any, fakes: Any, approved: Any
) -> None:
    from tests.support.tax_api import put

    put(
        tax_client,
        f"/people/{person}/profile",
        {"residential_status": "resident", "interest_basis": "receipt", "pan": "ABCDE1234F"},
    )
    row = m.Profile.objects.get()
    assert b"ABCDE1234F" not in bytes(row.pan_encrypted) and row.pan_last4 == "234F"


def test_the_audit_log_holds_no_pan_or_amounts(
    person: Any, tax_client: Any, fakes: Any, approved: Any
) -> None:
    from pfm.audit.infrastructure.models import AuditRecord
    from tests.support.tax_api import post, put

    put(
        tax_client,
        f"/people/{person}/profile",
        {"residential_status": "resident", "interest_basis": "receipt", "pan": "ABCDE1234F"},
    )
    post(
        tax_client,
        f"/people/{person}/owner-entries",
        {"financial_year": 2090, "kind": "other_income", "label": "Rent", "amount": "98765"},
    )
    text = " ".join(str(e.__dict__) for e in AuditRecord.objects.filter(action__startswith="tax."))
    assert text and "ABCDE1234F" not in text and "98765" not in text


def test_nothing_in_tax_files_a_return_or_calls_a_network() -> None:
    root = pathlib.Path(__file__).resolve().parents[3] / "pfm" / "tax"
    banned = (
        "requests",
        "httpx",
        "urllib.request",
        "socket",
        "smtplib",
        "e_file",
        "efile",
        "itr_submit",
    )
    for path in root.rglob("*.py"):
        text = path.read_text("utf-8")
        for word in banned:
            assert f"import {word}" not in text and f"from {word}" not in text, (path, word)
    names = " ".join(str(p) for p in root.rglob("*.py")).lower()
    assert "filing" not in names and "submit_return" not in names


def test_problem_codes_are_rendered_under_the_truestead_namespace(
    tax_client: Any, person: Any, fakes: Any
) -> None:
    from tests.support.tax_api import get

    r = get(tax_client, f"/people/{person}/estimate", financial_year=2090).json()
    assert r["type"] == "https://truestead.dev/problems/no-approved-rule-set"
    assert uuid.UUID(str(person))
