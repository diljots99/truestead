"""Row-level security, append-only, isolation, secrets, audit, nightly job, F03 hook."""

from __future__ import annotations

import datetime as dt
import re
import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.db import DatabaseError, connection, transaction
from rest_framework.test import APIClient

from pfm.audit.infrastructure.models import AuditRecord
from pfm.cards.application import events as card_events
from pfm.cards.application import nightly
from pfm.cards.infrastructure import tasks
from pfm.cards.infrastructure.models import CardLimitVersion, CardProfile, CardStatement
from pfm.common import events, tenancy
from pfm.ingestion.application import card_summary
from tests.integration.cards.conftest import call, record, spend, vault_document

pytestmark = pytest.mark.django_db
D = Decimal
NEW_TABLES = [
    "card_profile",
    "card_limit_version",
    "card_cycle_version",
    "card_add_on",
    "card_line_holder",
    "card_statement",
    "card_statement_points",
    "card_summary_mismatch",
    "card_emi_plan",
    "card_emi_instalment",
    "card_emi_mismatch",
    "card_line_classification",
    "card_dispute",
    "card_outside_payment",
    "card_settings",
]
APPEND_ONLY = [
    "card_limit_version",
    "card_cycle_version",
    "card_line_holder",
    "card_statement_points",
    "card_summary_mismatch",
    "card_emi_instalment",
    "card_emi_mismatch",
    "card_line_classification",
]


def test_every_new_table_has_forced_row_level_security(db) -> None:
    with connection.cursor() as c:
        c.execute(
            "SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class "
            "WHERE relname = ANY(%s)",
            [NEW_TABLES],
        )
        rows = {r[0]: (r[1], r[2]) for r in c.fetchall()}
    assert rows == {t: (True, True) for t in NEW_TABLES}


def test_append_only_tables_refuse_update_and_delete(owner_client, card, profile) -> None:
    row = CardLimitVersion.objects.filter(profile=profile).first()
    for sql in (
        f"UPDATE card_limit_version SET source = 'owner' WHERE id = '{row.id}'",
        f"DELETE FROM card_limit_version WHERE id = '{row.id}'",
    ):
        with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as c:
            c.execute(sql)


def test_a_statement_changes_only_its_superseded_link_once(owner_client, card) -> None:
    first = record(card, "a").statement_id
    second = record(card, "b", purchases=D("15100.00"), total_due=D("23560.00")).statement_id
    assert CardStatement.objects.get(id=first).superseded_by_id == second
    for sql in (
        f"UPDATE card_statement SET total_due = 1 WHERE id = '{second}'",
        f"UPDATE card_statement SET superseded_by_id = '{second}' WHERE id = '{first}'",
        f"DELETE FROM card_statement WHERE id = '{second}'",
    ):
        with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as c:
            c.execute(sql)


def test_the_identity_is_a_database_constraint(owner_client, card, profile) -> None:
    with pytest.raises(DatabaseError), transaction.atomic():
        CardStatement.objects.create(
            profile=profile,
            statement_date=dt.date(2026, 11, 1),
            due_date=dt.date(2026, 11, 20),
            opening_balance=D(1),
            purchases=D(1),
            emis_billed=D(0),
            interest=D(0),
            fees=D(0),
            taxes=D(0),
            payments_credits=D(0),
            total_due=D(5),
            minimum_due=D(1),
            source="document",
            document_id=vault_document("db"),
            identity_result="balanced",
            fact_status="verified",
        )


def test_another_household_sees_and_changes_nothing(
    owner_client, card, other_household, household
) -> None:
    sid = record(card, "a").statement_id
    spend(owner_client, card, "2026-11-10", "10.00")
    stranger = APIClient()
    stranger.force_authenticate(other_household["owner"])
    account = card["id"]
    with tenancy.tenant_context(other_household["tenant"].id):
        for url in (
            "/cards",
            "/card-dues",
            "/emi-plans",
            "/card-utilisation",
            "/card-costs?financial_year=2025",
        ):
            body = stranger.get(f"/api/v1{url}").json()
            assert body.get("results", body.get("cards")) in ([], None) or body["cards"] == []
        assert stranger.get("/api/v1/card-settings").status_code == 200
        gets = [
            f"/cards/{account}",
            f"/cards/{account}/limits",
            f"/cards/{account}/cycle",
            f"/cards/{account}/statements",
            f"/cards/{account}/statements/{sid}",
            f"/cards/{account}/bills",
            f"/cards/{account}/bills/{sid}",
            f"/cards/{account}/emi-plans",
            f"/cards/{account}/utilisation-trend",
            f"/cards/{account}/costs/lines?from=2026-01-01&to=2026-12-31",
            f"/cards/{account}/rewards",
            f"/cards/{account}/add-ons",
            f"/cards/{account}/disputes",
        ]
        for url in gets:
            assert stranger.get(f"/api/v1{url}").status_code == 404, url
        posts = {
            f"/cards/{account}/limits": {"effective_from": "2026-11-01", "limit": None},
            f"/cards/{account}/outside-payments": {
                "entry_id": str(uuid.uuid4()),
                "treatment": "gift",
                "payer_name": "x",
            },
            f"/cards/{account}/emi-plans": {
                "principal": {"amount": "1", "currency": "INR"},
                "start_date": "2026-11-01",
            },
            f"/cards/{account}/add-ons": {"holder_person_id": str(uuid.uuid4()), "last4": "1234"},
            f"/cards/{account}/disputes": {"entry_id": str(uuid.uuid4())},
            f"/cards/{account}/statements": {
                "statement_date": "2026-11-01",
                "due_date": "2026-11-20",
                "total_due": {"amount": "1", "currency": "INR"},
                "minimum_due": {"amount": "1", "currency": "INR"},
            },
            f"/cards/{account}/cycle": {
                "effective_from": "2026-11-01",
                "statement_day": 5,
                "due_days": 20,
            },
        }
        for url, body in posts.items():
            assert call(stranger, "post", url, body).status_code == 404, url
        assert call(stranger, "patch", f"/cards/{account}", {"variant": "x"}).status_code == 404
        assert (
            call(
                stranger,
                "put",
                f"/cards/{account}/line-types/{uuid.uuid4()}",
                {"charge_type": "late_fee"},
            ).status_code
            == 404
        )
    assert CardProfile.objects.count() == 1


def test_non_owner_members_cannot_change_a_card(owner_client, card, spouse) -> None:
    client, _ = spouse
    assert call(client, "get", f"/cards/{card['id']}").status_code == 404  # they cannot even see it
    assert (
        call(
            client,
            "put",
            "/card-settings",
            {"utilisation_threshold": "20", "default_gst_rate": "18"},
        ).status_code
        == 403
    )


def test_no_card_number_cvv_or_pin_anywhere(owner_client, card, profile) -> None:
    spend(owner_client, card, "2026-11-10", "10.00")
    record(card, "a")
    seen = []
    for url in (
        "/cards",
        f"/cards/{card['id']}",
        f"/cards/{card['id']}/statements",
        f"/cards/{card['id']}/bills",
        "/card-dues",
        "/card-utilisation",
        "/emi-plans",
        f"/cards/{card['id']}/rewards",
    ):
        seen.append(call(owner_client, "get", url).content.decode())
    text = "\n".join(seen)
    assert not re.search(r"\b\d{13,19}\b", text)
    assert not re.search(r'"(cvv|pin|card_number|account_number|number)"', text, re.I)
    for field in ("cvv", "pin", "card_number", "account_number"):
        refused = call(owner_client, "patch", f"/cards/{card['id']}", {field: "1234"})
        assert refused.status_code == 400
        assert (
            call(
                owner_client,
                "post",
                f"/cards/{card['id']}/add-ons",
                {"holder_person_id": str(uuid.uuid4()), "last4": "1234", field: "1"},
            ).status_code
            == 400
        )


def test_the_schema_has_no_payment_operation(owner_client) -> None:
    from drf_spectacular.generators import SchemaGenerator

    paths = SchemaGenerator().get_schema(request=None, public=True)["paths"]
    card_paths = {p: ops for p, ops in paths.items() if "card" in p or "emi-plans" in p}
    assert card_paths
    assert not [p for p in card_paths if re.search(r"/(pay|payments?|pay-bill|transfer)(/|$)", p)]
    for ops in card_paths.values():
        assert not any(
            "pay"
            in (op.get("operationId") or "").lower().replace("outside", "").replace("payments", "")
            for op in ops.values()
        )


def test_points_never_enter_balances(owner_client, card, profile) -> None:
    from pfm.cards.application import dto
    from pfm.ledger.application import accounts_port

    record(card, "p", points=dto.PointsLine(0, 5000, 0, 0, 5000))
    assert (
        accounts_port.balances([uuid.UUID(card["ledger_account_id"])], None)[
            uuid.UUID(card["ledger_account_id"])
        ].amount
        == 0
    )


def test_every_change_writes_an_audit_record(owner_client, card, profile, folks, spouse) -> None:
    _, person = spouse
    record(card, "a")
    call(
        owner_client,
        "post",
        f"/cards/{card['id']}/limits",
        {"effective_from": "2026-10-01", "limit": None},
    )
    call(
        owner_client,
        "post",
        f"/cards/{card['id']}/emi-plans",
        {"principal": {"amount": "1000", "currency": "INR"}, "start_date": "2026-10-01"},
    )
    charge = spend(owner_client, card, "2026-11-10", "10.00")
    call(owner_client, "post", f"/cards/{card['id']}/disputes", {"entry_id": charge["id"]})
    call(
        owner_client,
        "post",
        f"/cards/{card['id']}/add-ons",
        {"holder_person_id": str(person), "last4": "1234"},
    )
    call(owner_client, "patch", f"/cards/{card['id']}", {"variant": "x"})
    call(
        owner_client,
        "put",
        "/card-settings",
        {"utilisation_threshold": "25", "default_gst_rate": "18"},
    )
    call(
        owner_client,
        "post",
        f"/cards/{card['id']}/statements",
        {
            "statement_date": "2026-10-01",
            "due_date": "2026-10-20",
            "total_due": {"amount": "1", "currency": "INR"},
            "minimum_due": {"amount": "1", "currency": "INR"},
        },
    )
    actions = set(AuditRecord.objects.values_list("action", flat=True))
    assert {
        "record_statement",
        "card_limit_change",
        "create",
        "dispute_mark",
        "add_on_create",
        "update",
        "manual_bill",
        "additional_viewers",
    } <= actions


def test_nightly_refresh_publishes_a_change_from_yesterday(owner_client, card, fixed_clock) -> None:
    sid = record(
        card, "a", statement_date=dt.date(2026, 11, 1), due_date=dt.date(2026, 11, 29)
    ).statement_id
    seen: list[Any] = []
    events.register(card_events.CardBillStatusChanged, seen.append)
    try:
        assert nightly.refresh_statuses(dt.date(2026, 11, 29)) == 0
        assert nightly.refresh_statuses(dt.date(2026, 11, 30)) == 1
        assert [(e.old, e.new, e.statement_id) for e in seen] == [("due", "overdue", sid)]
        from pfm.identity.application.membership import current_tenant

        assert (
            tasks.refresh_bill_statuses_for(str(current_tenant().id)) == 1
        )  # a daily comparison: today against yesterday
        assert tasks.refresh_bill_statuses() == 1
    finally:
        events.clear(card_events.CardBillStatusChanged)


def test_f03_hook_records_totals_with_unknown_due_date(owner_client, card) -> None:
    from pfm.cards.application import ingestion_hook

    ingestion_hook.register()  # other tests may have cleared F03's hook
    summary = card_summary.CardSummary(
        D("8460.00"),
        D("23460.00"),
        dt.date(2026, 10, 19),
        dt.date(2026, 11, 18),
        dt.date(2026, 11, 18),
        D("15000.00"),
        D("0"),
    )
    doc = vault_document("hook")
    account = uuid.UUID(card["id"])
    assert card_summary.check(account, summary).balanced
    made = card_summary.record(account, summary, doc, [])
    row = CardStatement.objects.get(id=made.statement_id)
    assert (row.due_date, row.minimum_due, row.fact_status) == (None, None, "verified")
    bad = card_summary.CardSummary(
        D("1"), D("5"), None, None, dt.date(2026, 12, 18), D("1"), D("0")
    )
    result = card_summary.record(account, bad, vault_document("hook2"), [])
    assert result.difference == D("3")  # nothing recorded; F03 can read why
    assert not card_summary.check(account, bad).balanced
    nodate = card_summary.CardSummary(D("1"), D("2"), None, None, None, D("1"), D("0"))
    assert (
        card_summary.check(account, nodate).balanced
        and card_summary.record(account, nodate, doc, []) is None
    )
    assert CardStatement.objects.count() == 1
