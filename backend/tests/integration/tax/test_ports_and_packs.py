# ruff: noqa: F811
"""Real port adapters (against the real modules where cheap, patched where not), pack building,
the Celery tasks and the rule-set loader command."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from pfm.documents.application import services as vault
from pfm.tax.application import packs
from pfm.tax.application import ports as tax_ports
from pfm.tax.domain.types import DeductionItem, SalaryItem, SourceRef
from pfm.tax.infrastructure import models as m
from pfm.tax.infrastructure import ports_impl as impl
from pfm.tax.infrastructure import tasks
from tests.support.networth import post_entry
from tests.support.tax import FY, approved, audit, fakes, person, publish, synthetic, tax_client  # noqa: F401
from tests.support.tax_api import get, post

pytestmark = pytest.mark.django_db
D = Decimal
ASOF = "2090-10-01"


def seed(fakes: Any) -> None:
    fakes.ledger.salary_rows = [SalaryItem("Acme", D(1200000))]
    fakes.ledger.deduction_rows = [
        DeductionItem("PPF", "ppf", D(100000), source_refs=(SourceRef("ledger", "entry", "e1"),))
    ]


# --- packs ------------------------------------------------------------------------------------


def test_pack_is_built_from_a_snapshot_with_masked_pan(
    tax_client: Any,
    person: Any,
    approved: Any,
    fakes: Any,
    monkeypatch: pytest.MonkeyPatch,
    settings: Any,
) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    seed(fakes)
    tax_client.put(
        f"/api/v1/tax/people/{person}/profile",
        {"residential_status": "resident", "interest_basis": "receipt", "pan": "ABCDE1234F"},
        format="json",
        HTTP_IDEMPOTENCY_KEY="k-prof",
    )
    url = f"/people/{person}/packs"
    monkeypatch.setattr("pfm.tax.api.base.recently_authenticated", lambda r: False)
    assert post(tax_client, url, {"financial_year": FY}).status_code == 401
    monkeypatch.setattr("pfm.tax.api.base.recently_authenticated", lambda r: True)
    assert post(tax_client, url, {"financial_year": "x"}).status_code == 422
    sid = post(
        tax_client, f"/people/{person}/snapshots", {"financial_year": FY, "as_of": ASOF}
    ).json()["id"]
    r = post(tax_client, url, {"financial_year": FY, "snapshot_id": sid, "as_of": ASOF})
    assert r.status_code == 202
    pack = get(tax_client, f"/packs/{r.json()['id']}").json()
    assert pack["status"] == "ready" and pack["pan_mode"] == "masked"
    assert pack["xlsx_document_id"] and pack["pdf_document_id"]
    assert get(tax_client, url).json()["items"][0]["id"] == pack["id"]
    row = m.Pack.objects.get(id=pack["id"])
    model = packs.build_model(
        _actor(tax_client), person, FY, row.snapshot, dt.date(2090, 10, 1), "masked"
    )
    assert model["pan"] == "XXXXXX234F" and "ABCDE1234F" not in json.dumps(model, default=str)
    full = packs.build_model(_actor(tax_client), person, FY, None, dt.date(2090, 10, 1), "full")
    assert full["pan"] == "ABCDE1234F" and full["from_snapshot"] is None
    # an unknown snapshot, another year's snapshot and a missing pack
    assert (
        post(tax_client, url, {"financial_year": FY, "snapshot_id": str(uuid.uuid4())}).status_code
        == 404
    )
    assert get(tax_client, f"/packs/{uuid.uuid4()}").status_code == 404
    owner_full = post(
        tax_client, url, {"financial_year": FY, "include_full_pan": True, "as_of": ASOF}
    ).json()
    assert owner_full["pan_mode"] == "full"


def _actor(client: Any) -> Any:
    from pfm.identity.application.membership import owner_actor

    return owner_actor()


def test_member_cannot_request_a_full_pan_pack(
    member: Any, fakes: Any, approved: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, membership = member
    fakes.people.known.add(membership.person_id)
    monkeypatch.setattr("pfm.tax.api.base.recently_authenticated", lambda r: True)
    r = post(
        client,
        f"/people/{membership.person_id}/packs",
        {"financial_year": FY, "include_full_pan": True},
    )
    assert r.status_code == 403


def test_a_pack_that_cannot_be_built_is_marked_failed(
    person: Any, approved: Any, fakes: Any, audit: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pfm.identity.application.membership import owner_actor

    actor = owner_actor()
    pack = packs.request(actor, audit, person, FY, {"as_of": ASOF})
    monkeypatch.setattr(
        vault, "store", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("vault down"))
    )
    done = packs.build(actor, audit, pack)
    assert done.status == "failed" and "vault down" in done.failure_reason
    assert done.xlsx_document_id is None
    with pytest.raises(Exception, match=r"as_of"):
        packs.request(actor, audit, person, FY, {"as_of": "nope"})


def test_task_builds_a_pack_and_checks_snapshots(
    tax_client: Any, person: Any, approved: Any, fakes: Any, household: Any, audit: Any
) -> None:
    from pfm.common.tenancy import current_tenant_id

    seed(fakes)
    actor = _actor(tax_client)
    pack = packs.request(actor, audit, person, FY, {"as_of": ASOF})
    status = tasks.build_pack(str(current_tenant_id()), str(pack.id), household["owner"].pk)
    assert status == "ready"
    assert tasks.check_snapshots() == 0
    post(tax_client, f"/people/{person}/snapshots", {"financial_year": FY, "as_of": ASOF})
    assert tasks.check_snapshots() == 0


# --- loader command ----------------------------------------------------------------------------


def test_load_rule_set_command(household: Any, tmp_path: Any, capsys: Any) -> None:
    path = tmp_path / "rules.json"
    path.write_text(json.dumps(synthetic()), "utf-8")
    call_command("tax_load_rule_set", str(path), "--tenant", str(household["tenant"].id))
    assert m.RuleSetDraft.objects.filter(status="checked_passed").count() == 1
    assert m.RuleSetVersion.objects.count() == 0
    call_command(
        "tax_load_rule_set",
        str(path),
        "--tenant",
        str(household["tenant"].id),
        "--approve-for-test",
    )
    assert m.RuleSetVersion.objects.count() == 1
    bad = synthetic()
    bad["worked_examples"][0]["expected"]["total_tax"] = "1"
    path.write_text(json.dumps(bad), "utf-8")
    with pytest.raises(CommandError, match="Checks did not pass"):
        call_command("tax_load_rule_set", str(path), "--tenant", str(household["tenant"].id))


def test_load_rule_set_without_an_owner(
    db: None, tmp_path: Any, monkeypatch: pytest.MonkeyPatch, household: Any
) -> None:
    path = tmp_path / "r.json"
    path.write_text(json.dumps(synthetic()), "utf-8")
    monkeypatch.setattr(
        "pfm.tax.infrastructure.management.commands.tax_load_rule_set.owner_actor", lambda: None
    )
    with pytest.raises(CommandError, match="no active owner"):
        call_command("tax_load_rule_set", str(path), "--tenant", str(household["tenant"].id))


# --- real adapters -----------------------------------------------------------------------------


def test_people_ledger_obligations_and_default_ports(
    household: Any, person: Any, accounts: Any
) -> None:
    people = impl.PeopleAdapter()
    assert people.exists(person) and not people.exists(uuid.uuid4())
    assert people.is_primary(person) and people.name(person)
    ledger = impl.LedgerAdapter()
    assert (
        ledger.salary(person, FY)
        == ledger.other_income(person, FY)
        == []
        == ledger.tax_deducted(person, FY)
    )
    assert ledger.deduction_payments(person, FY) == []
    entry = post_entry(
        dt.date(2090, 6, 10), [(accounts["hdfc"], "C", "400"), (accounts["expenses"], "D", "400")]
    )
    view = ledger.entry(SourceRef("ledger", "entry", str(entry.id)))
    assert view is not None and view.amount == D(400) and view.posted_on == dt.date(2090, 6, 10)
    assert ledger.entry(SourceRef("ledger", "entry", "not-a-uuid")) is None
    assert ledger.entry(SourceRef("ledger", "entry", str(uuid.uuid4()))) is None
    assert ledger.entry(SourceRef("loans", "entry", str(entry.id))) is None

    dep = impl.DepositsAdapter()
    assert (
        dep.interest(person, FY, "receipt")
        == dep.tax_deducted(person, FY)
        == dep.foreign_accounts(person, FY)
        == dep.joint_unknown(person, FY)
        == []
    )
    docs = impl.DocumentsAdapter()
    assert docs.form16s(person, FY) == [] and docs.read_ais(uuid.uuid4(), "ais", FY) is None
    assert impl.ForecastAdapter().projected_other_income(person, FY, dt.date(2090, 6, 1)) == 0

    obligations = impl.ObligationsAdapter()
    due = dt.date(2090, 6, 15)
    a = obligations.upsert_expected("tax:p:2090:1", person, due, D(1000), "Advance tax")
    b = obligations.upsert_expected("tax:p:2090:1", person, due, D(1000), "Advance tax")
    assert a.id == b.id and a.module == "obligations"
    c = obligations.upsert_expected("tax:p:2090:2", person, due, D(500), "Advance tax 2")
    assert c.id != a.id
    ports = impl.build_default_ports()
    assert isinstance(ports.ledger, impl.LedgerAdapter) and isinstance(
        ports.people, impl.PeopleAdapter
    )
    tax_ports.set_ports(None)
    assert tax_ports.get_ports().people is not None
    tax_ports.set_ports(None)


def test_loans_adapter_attributes_by_legal_share(
    household: Any, person: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    summary = SimpleNamespace(
        purpose="let_out",
        interest_paid=D(1000),
        principal_repaid=D(400),
        holders=[(person, D(50), D(50)), (uuid.uuid4(), D(50), D(50))],
        flagged=True,
        difference_interest=D(12),
    )
    other = SimpleNamespace(
        **{
            **summary.__dict__,
            "holders": [(uuid.uuid4(), D(100), D(100))],
            "principal_repaid": D(0),
        }
    )
    loans = [
        SimpleNamespace(id=uuid.uuid4(), financial_account_id=1),
        SimpleNamespace(id=uuid.uuid4(), financial_account_id=2),
        SimpleNamespace(id=uuid.uuid4(), financial_account_id=3),
    ]
    summaries = {1: summary, 2: other, 3: None}
    monkeypatch.setattr(
        "pfm.loans.infrastructure.models.Loan.objects", SimpleNamespace(filter=lambda **k: loans)
    )
    monkeypatch.setattr(
        "pfm.accounts.application.loan_port.system_loan_account",
        lambda fid: None if summaries[fid] is None else SimpleNamespace(id=fid),
    )
    monkeypatch.setattr(
        "pfm.loans.application.tax.summary", lambda loan, acct, fy: summaries[acct.id]
    )
    adapter = impl.LoansAdapter()
    props = adapter.properties(person, FY)
    assert len(props) == 1 and props[0].interest_paid == D(500) and props[0].kind == "let_out"
    ded = adapter.deductions(person, FY)
    assert len(ded) == 1 and ded[0].amount == D(200) and ded[0].kind == "loan_principal"
    assert "differs" in adapter.certificate_differences(person, FY)[0]
    summary.purpose, summary.flagged = None, False
    assert (
        adapter.properties(person, FY)[0].kind == "self_occupied"
        and adapter.certificate_differences(person, FY) == []
    )


def test_investments_adapter_maps_public_facts_for_the_owner_only(
    household: Any, person: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pfm.investments.application import public

    monkeypatch.setattr(
        public,
        "realised_gains",
        lambda fy: [
            {
                "holding_name": "Fund",
                "asset_class": "equity_mutual_fund",
                "acquisition_date": "2089-01-01",
                "sale_date": "2090-08-01",
                "proceeds_inr": "150",
                "proceeds": "1",
                "cost_inr": "100",
                "cost": "1",
                "holding_id": "h1",
            },
            {
                "holding_name": "Gold",
                "asset_class": "gold",
                "acquisition_date": "2089-01-01",
                "sale_date": "2090-08-01",
                "proceeds_inr": None,
                "proceeds": "90",
                "cost_inr": None,
                "cost": "80",
                "holding_id": "h2",
            },
        ],
    )
    monkeypatch.setattr(
        public,
        "income_summary",
        lambda fy: [
            {
                "holding_name": "Fund",
                "holding_id": "h1",
                "gross": "10",
                "tds": "1",
                "currency": "INR",
            },
            {"holding_name": "US", "holding_id": "h3", "gross": "5", "tds": "0", "currency": "USD"},
        ],
    )
    monkeypatch.setattr(
        public,
        "section_80c_contributions",
        lambda fy: [
            {"scheme": "ppf", "amount": "5000", "holding_id": "h4"},
            {"scheme": "nps", "amount": "0", "holding_id": "h5"},
        ],
    )
    monkeypatch.setattr(
        public,
        "foreign_asset_statement",
        lambda fy: [
            {"holding_name": "US ETF", "closing_value": None, "currency": "USD"},
        ],
    )
    inv = impl.InvestmentsAdapter()
    gains = inv.gains(person, FY)
    assert [g.asset_type for g in gains] == ["listed_equity", "other"] and gains[1].proceeds == D(
        90
    )
    income = inv.income(person, FY)
    assert len(income) == 1 and income[0].tds == D(1)
    assert [d.kind for d in inv.deductions(person, FY)] == ["ppf"]
    assert inv.tax_deducted(person, FY)[0].amount == D(1)
    assert inv.foreign_holdings(person, FY)[0].currency == "USD"
    assert inv.platform_facts(person, FY)[0].category == "dividend"
    stranger = uuid.uuid4()
    for call in (
        inv.gains,
        inv.income,
        inv.deductions,
        inv.tax_deducted,
        inv.foreign_holdings,
        inv.platform_facts,
    ):
        assert call(stranger, FY) == []
