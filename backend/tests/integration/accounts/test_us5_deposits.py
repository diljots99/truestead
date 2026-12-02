"""T086: US5 scenarios 1 to 6, interest and tax, closing, renewal and existing deposits."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.accounts.infrastructure.models import DepositTerms, FinancialAccount
from pfm.audit.infrastructure.models import AuditRecord
from pfm.ledger.application import queries
from pfm.ledger.infrastructure.models import (
    ExpectedEntry,
    JournalEntry,
    LedgerAccount,
    RecurringItem,
)
from tests.integration.accounts.conftest import inr, post, sole

pytestmark = pytest.mark.django_db


def total(code: str) -> str:
    return queries.account_balance(LedgerAccount.objects.get(code=code)).as_string()


def balance(account: dict[str, Any] | str) -> str:
    ledger = account["ledger_account_id"] if isinstance(account, dict) else account
    return queries.account_balance(LedgerAccount.objects.get(id=ledger)).as_string()


@pytest.fixture
def savings(register: Any) -> dict[str, Any]:
    return register(open_date="2026-04-01", opening_balance=inr("200000.00")).json()  # type: ignore[no-any-return]


def terms(savings: dict[str, Any], **over: Any) -> dict[str, Any]:
    body = {
        "principal": inr("100000.00"),
        "rate_pct": "7",
        "compounding": "quarterly",
        "payout": "quarterly",
        "start_date": "2026-11-05",
        "tenure_months": 12,
        "tenure_days": 0,
        "linked_account_id": savings["id"],
        "auto_renew": "none",
    }
    body.update(over)
    return body


def open_fd(client: APIClient, folks: dict[str, Any], savings: dict[str, Any], **over: Any) -> Any:
    body = {
        "kind": "fd",
        "nickname": "HDFC FD",
        "institution_code": "HDFC",
        "holders": sole(folks["owner"]),
        "terms": terms(savings),
    }
    body.update(over)
    return post(client, "/deposits", body)


def test_scenarios_1_and_2_funding_is_a_transfer_and_the_maturity_value_is_a_projection(
    owner_client: APIClient, folks: dict[str, Any], savings: dict[str, Any], household: Any
) -> None:
    made = open_fd(owner_client, folks, savings)
    assert made.status_code == 201, made.json()
    fd = made.json()
    assert balance(savings) == "100000.00" and balance(fd["account"]) == "100000.00"
    assert (total("SYS-HOUSEHOLD-EXPENSES"), total("SYS-HOUSEHOLD-INCOME")) == ("0.00", "0.00")
    assert (
        fd["account"]["type"] == "fixed_deposit" and fd["account"]["statements_expected"] is False
    )
    projection = fd["projection"]
    assert projection["label"] == "Projection" and projection["maturity_date"] == "2027-11-05"
    assert projection["maturity_amount"] == inr("107185.90")
    assert projection["rate_pct"] == "7" or projection["rate_pct"].startswith("7")
    assert "Quarterly compounding" in projection["method"]
    assert fd["account"]["balance"] == inr("100000.00")  # the actual balance is separate
    assert fd["interest_credited_to_date"] == inr("0.00") and fd["predecessor_id"] is None
    assert (
        owner_client.get(f"/api/v1/deposits/{fd['account']['id']}").json()["terms"]["payout"]
        == "quarterly"
    )
    assert AuditRecord.objects.filter(action="create", object_type="deposit").count() == 1


def test_scenario_3_interest_is_income_with_the_tax_recorded_apart(
    owner_client: APIClient, folks: dict[str, Any], savings: dict[str, Any]
) -> None:
    fd = open_fd(owner_client, folks, savings).json()
    url = f"/deposits/{fd['account']['id']}/interest-credits"
    credit = post(
        owner_client,
        url,
        {"date": "2026-11-20", "gross_interest": inr("1750.00"), "tds": inr("175.00")},
    )
    assert credit.status_code == 201, credit.json()
    assert total("SYS-HOUSEHOLD-INCOME") == "1750.00" and total("SYS-TDS") == "175.00"
    assert balance(savings) == "101575.00" and balance(fd["account"]) == "100000.00"  # paid out
    shown = owner_client.get(f"/api/v1/deposits/{fd['account']['id']}").json()
    assert shown["interest_credited_to_date"] == inr("1750.00") and shown["tds_to_date"] == inr(
        "175.00"
    )
    assert (
        queries.trial_balance(__import__("datetime").date(2026, 11, 30))["totals_by_currency"][0][
            "net"
        ]
        == "0.00"
    )


def test_a_cumulative_deposit_credits_interest_to_itself(
    owner_client: APIClient, folks: dict[str, Any], savings: dict[str, Any]
) -> None:
    fd = open_fd(owner_client, folks, savings, terms=terms(savings, payout="cumulative")).json()
    post(
        owner_client,
        f"/deposits/{fd['account']['id']}/interest-credits",
        {"date": "2026-11-20", "gross_interest": inr("1000.00")},
    )
    assert balance(fd["account"]) == "101000.00" and balance(savings) == "100000.00"
    assert total("SYS-TDS") == "0.00"


def test_scenario_4_closing_early_records_a_shortfall_as_a_penalty(
    owner_client: APIClient, folks: dict[str, Any], savings: dict[str, Any]
) -> None:
    fd = open_fd(owner_client, folks, savings).json()
    url = f"/deposits/{fd['account']['id']}/maturity"
    wrong = post(
        owner_client, url, {"date": "2026-11-25", "payout": inr("99000.00"), "premature": False}
    )
    assert wrong.status_code == 422 and "premature" in wrong.json()["detail"].lower()
    done = post(
        owner_client, url, {"date": "2026-11-25", "payout": inr("99000.00"), "premature": True}
    )
    assert done.status_code == 201, done.json()
    assert total("SYS-HOUSEHOLD-EXPENSES") == "1000.00"  # the penalty
    assert balance(savings) == "199000.00" and balance(fd["account"]) == "0.00"
    row = FinancialAccount.objects.get(id=fd["account"]["id"])
    assert row.state == "closed" and str(row.close_date) == "2026-11-25"
    assert (
        post(
            owner_client, url, {"date": "2026-11-26", "payout": inr("1.00"), "premature": True}
        ).status_code
        == 409
    )
    assert (
        post(
            owner_client,
            f"/deposits/{fd['account']['id']}/interest-credits",
            {"date": "2026-11-26", "gross_interest": inr("1.00")},
        ).status_code
        == 409
    )


def test_maturity_above_the_balance_posts_the_final_interest_with_tax(
    owner_client: APIClient, folks: dict[str, Any], savings: dict[str, Any]
) -> None:
    fd = open_fd(
        owner_client, folks, savings, terms=terms(savings, start_date="2026-04-05", tenure_months=6)
    ).json()
    url = f"/deposits/{fd['account']['id']}/maturity"
    early = post(
        owner_client, url, {"date": "2026-10-04", "payout": inr("107000.00"), "premature": False}
    )
    assert early.status_code == 422
    late = post(
        owner_client, url, {"date": "2026-10-06", "payout": inr("107000.00"), "premature": True}
    )
    assert late.status_code == 422 and "premature" in late.json()["detail"]
    done = post(
        owner_client,
        url,
        {
            "date": "2026-10-05",
            "payout": inr("106300.00"),
            "tds": inr("700.00"),
            "premature": False,
        },
    )
    assert done.status_code == 201, done.json()
    assert total("SYS-HOUSEHOLD-INCOME") == "7000.00" and total("SYS-TDS") == "700.00"
    assert balance(savings) == "206300.00" and balance(fd["account"]) == "0.00"
    assert total("SYS-HOUSEHOLD-EXPENSES") == "0.00"  # a payout is not spending


def test_scenario_5_renewal_creates_a_linked_successor_and_closes_the_old_deposit(
    owner_client: APIClient, folks: dict[str, Any], savings: dict[str, Any]
) -> None:
    fd = open_fd(
        owner_client,
        folks,
        savings,
        terms=terms(savings, payout="cumulative", auto_renew="principal"),
    ).json()
    old_id = fd["account"]["id"]
    post(
        owner_client,
        f"/deposits/{old_id}/interest-credits",
        {"date": "2026-11-20", "gross_interest": inr("2000.00")},
    )
    new_terms = terms(
        savings, start_date="2026-11-30", principal=inr("100000.00"), payout="cumulative"
    )
    too_much = post(
        owner_client,
        f"/deposits/{old_id}/renewal",
        {"date": "2026-11-30", "terms": {**new_terms, "principal": inr("999999.00")}},
    )
    assert too_much.status_code == 409
    renewed = post(
        owner_client, f"/deposits/{old_id}/renewal", {"date": "2026-11-30", "terms": new_terms}
    )
    assert renewed.status_code == 201, renewed.json()
    new = renewed.json()
    assert new["predecessor_id"] == old_id and new["account"]["nickname"] == "HDFC FD (renewed)"
    assert balance(new["account"]) == "100000.00" and balance(fd["account"]) == "0.00"
    assert balance(savings) == "102000.00"  # the interest not renewed went back to savings
    old = FinancialAccount.objects.get(id=old_id)
    assert old.state == "closed" and str(old.successor_id) == new["account"]["id"]
    assert (
        post(
            owner_client, f"/deposits/{old_id}/renewal", {"date": "2026-11-30", "terms": new_terms}
        ).status_code
        == 409
    )


def test_scenario_6_a_recurring_deposit_creates_a_monthly_expected_transfer(
    owner_client: APIClient, folks: dict[str, Any], savings: dict[str, Any]
) -> None:
    made = post(
        owner_client,
        "/deposits",
        {
            "kind": "rd",
            "nickname": "Monthly RD",
            "institution_code": "HDFC",
            "holders": sole(folks["owner"]),
            "terms": {
                "instalment": inr("5000.00"),
                "rate_pct": "6.5",
                "start_date": "2026-10-05",
                "tenure_months": 12,
                "linked_account_id": savings["id"],
            },
        },
    )
    assert made.status_code == 201, made.json()
    rd = made.json()
    item = RecurringItem.objects.get()
    assert (
        item.kind == "transfer" and str(item.amount) == "5000.0000" and item.frequency == "monthly"
    )
    assert item.to_account_id == __import__("uuid").UUID(rd["account"]["ledger_account_id"])
    assert DepositTerms.objects.get().recurring_item_id == item.id
    assert rd["projection"]["maturity_amount"]["amount"] and rd["terms"]["payout"] == "cumulative"
    first = ExpectedEntry.objects.filter(recurring_item=item).order_by("occurrence_date").first()
    assert first is not None
    paid = post(
        owner_client,
        "/transactions",
        {
            "kind": "transfer",
            "date": "2026-10-05",
            "description": "RD instalment",
            "amount": inr("5000.00"),
            "from_account_id": savings["ledger_account_id"],
            "to_account_id": rd["account"]["ledger_account_id"],
        },
    ).json()
    confirmed = post(
        owner_client, f"/expected-entries/{first.id}/confirm", {"entry_id": paid["id"]}
    )
    assert confirmed.status_code == 200, confirmed.json()
    assert balance(rd["account"]) == "5000.00" and total("SYS-HOUSEHOLD-EXPENSES") == "0.00"
    closed = post(
        owner_client,
        f"/deposits/{rd['account']['id']}/maturity",
        {"date": "2026-11-20", "payout": inr("5000.00"), "premature": True},
    )
    assert closed.status_code == 201, closed.json()
    assert RecurringItem.objects.get().state == "ended"


def test_a_deposit_that_already_exists_opens_with_its_balance_and_moves_no_money(
    owner_client: APIClient, folks: dict[str, Any], savings: dict[str, Any]
) -> None:
    made = open_fd(
        owner_client,
        folks,
        savings,
        existing=True,
        existing_balance=inr("120000.00"),
        terms=terms(savings, start_date="2026-01-10"),
    )
    assert made.status_code == 201, made.json()
    assert balance(made.json()["account"]) == "120000.00" and balance(savings) == "200000.00"
    assert JournalEntry.objects.filter(kind="transfer").count() == 0
    assert (
        open_fd(
            owner_client, folks, savings, existing=True, nickname="Other", terms=terms(savings)
        ).status_code
        == 422
    )
    rd = post(
        owner_client,
        "/deposits",
        {
            "kind": "rd",
            "nickname": "RD",
            "existing": True,
            "existing_balance": inr("1.00"),
            "holders": sole(folks["owner"]),
            "terms": {
                "instalment": inr("100.00"),
                "rate_pct": "6",
                "start_date": "2026-10-05",
                "tenure_months": 12,
                "linked_account_id": savings["id"],
            },
        },
    )
    assert rd.status_code == 422


def test_bad_terms_and_non_owners_are_refused(
    owner_client: APIClient,
    folks: dict[str, Any],
    savings: dict[str, Any],
    register: Any,
    member: tuple[APIClient, Any],
) -> None:
    card = register(
        type="credit_card",
        institution_code="ICICI",
        nickname="Card",
        last4="9999",
        opening_balance=inr("0.00"),
        credit_limit=inr("1000.00"),
    ).json()
    cases = [
        terms(savings, rate_pct="0"),
        terms(savings, rate_pct="101"),
        terms(savings, tenure_months=None, tenure_days=None),
        terms(savings, maturity_date="2026-11-05"),
        terms(savings, principal=None),
        terms(
            savings,
            principal=inr(
                "5.00",
            )
            | {"currency": "USD"},
        ),
        terms(savings, instalment=inr("5.00")),
        terms(savings, linked_account_id=card["id"]),
        terms(savings, tenure_months=0, tenure_days=0),
        terms(savings, start_date="2027-01-01"),
    ]
    for bad in cases:
        assert open_fd(owner_client, folks, savings, terms=bad).status_code in (400, 422), bad
    assert (
        open_fd(
            owner_client,
            folks,
            savings,
            terms=terms(savings, maturity_date="2027-02-01", tenure_months=None, tenure_days=None),
        ).status_code
        == 201
    )
    client, _ = member
    assert open_fd(client, folks, savings, nickname="Mine").status_code == 403
    bad_rd = {
        "kind": "rd",
        "nickname": "RD",
        "holders": sole(folks["owner"]),
        "terms": {
            "principal": inr("1.00"),
            "instalment": inr("100.00"),
            "rate_pct": "6",
            "start_date": "2026-10-05",
            "tenure_months": 12,
            "linked_account_id": savings["id"],
        },
    }
    assert post(owner_client, "/deposits", bad_rd).status_code == 422
    assert owner_client.get(f"/api/v1/deposits/{savings['id']}").status_code == 404  # not a deposit


def test_service_rules_the_api_already_checks_hold_when_called_directly(
    owner_client: APIClient, folks: dict[str, Any], savings: dict[str, Any], household: Any
) -> None:
    import datetime as dt
    import uuid
    from decimal import Decimal

    from pfm.accounts.application import deposits as svc
    from pfm.audit.application.services import AuditActor
    from pfm.common.money import Money
    from pfm.common.problems import Problem
    from pfm.identity.application.membership import actor_for
    from pfm.ledger.application.posting import PostingContext

    owner = actor_for(household["owner"].pk)
    audit = AuditActor("user", "t", "api", "")
    ctx = PostingContext(actor=audit)
    ok = svc.TermsInput(
        rate_pct=Decimal(7),
        start_date=dt.date(2026, 11, 5),
        linked_account_id=uuid.UUID(savings["id"]),
        principal=Money("1000"),
        tenure_months=12,
    )

    def request(kind: str = "fd", **t: Any) -> svc.OpenRequest:
        from dataclasses import replace

        return svc.OpenRequest(
            kind=kind,
            nickname="X",
            holders=[(folks["owner"], Decimal(100), None)],
            terms=replace(ok, **t),
            institution_code="HDFC",
        )

    for bad in (
        request("bond"),
        request(compounding="weekly"),
        request(payout="sometimes"),
        request(auto_renew="always"),
    ):
        with pytest.raises(Problem):
            svc.open_deposit(owner, audit, bad, ctx)
    FinancialAccount.objects.filter(id=savings["id"]).update(state="closed")
    with pytest.raises(Problem, match="closed"):
        svc.open_deposit(owner, audit, request(), ctx)
    FinancialAccount.objects.filter(id=savings["id"]).update(state="open")
    fd = open_fd(owner_client, folks, savings).json()
    terms_row = DepositTerms.objects.get(account_id=fd["account"]["id"])
    usd = Money("5", "USD")
    with pytest.raises(Problem, match="INR"):
        svc.interest_credit(owner, audit, terms_row, on=dt.date(2026, 11, 20), gross=usd, tds=None)
    with pytest.raises(Problem, match="INR"):
        svc.mature(
            owner,
            audit,
            terms_row,
            on=dt.date(2026, 11, 20),
            payout=usd,
            tds=None,
            premature=True,
            payout_account_id=None,
            ctx=ctx,
        )
    for bad_day in (dt.date(2026, 1, 1), dt.date(2027, 1, 1)):
        with pytest.raises(Problem):
            svc.interest_credit(owner, audit, terms_row, on=bad_day, gross=Money("5"), tds=None)
        with pytest.raises(Problem):
            svc.mature(
                owner,
                audit,
                terms_row,
                on=bad_day,
                payout=Money("5"),
                tds=None,
                premature=True,
                payout_account_id=None,
                ctx=ctx,
            )
    url = f"/deposits/{fd['account']['id']}"
    assert (
        post(
            owner_client,
            url + "/interest-credits",
            {"date": "2026-11-20", "gross_interest": inr("100.00"), "tds": inr("200.00")},
        ).status_code
        == 422
    )
    assert (
        post(
            owner_client,
            url + "/maturity",
            {"date": "2026-12-01", "payout": inr("100000.00"), "premature": True},
        ).status_code
        == 422
    )  # a future date
    assert (
        post(
            owner_client,
            url + "/maturity",
            {
                "date": "2026-11-20",
                "payout": inr("99000.00"),
                "tds": inr("5.00"),
                "premature": True,
            },
        ).status_code
        == 422
    )
    renewal = {"date": "2026-11-30", "terms": terms(savings, start_date="2026-11-29")}
    assert post(owner_client, url + "/renewal", renewal).status_code == 422
    rd = post(
        owner_client,
        "/deposits",
        {
            "kind": "rd",
            "nickname": "RD",
            "institution_code": "HDFC",
            "holders": sole(folks["owner"]),
            "terms": {
                "instalment": inr("100.00"),
                "rate_pct": "6",
                "start_date": "2026-10-05",
                "tenure_months": 6,
                "linked_account_id": savings["id"],
            },
        },
    ).json()
    assert (
        post(
            owner_client,
            f"/deposits/{rd['account']['id']}/renewal",
            {"date": "2026-11-30", "terms": terms(savings, start_date="2026-11-30")},
        ).status_code
        == 422
    )
    no_principal = svc.TermsInput(
        rate_pct=Decimal(7),
        start_date=dt.date(2026, 11, 30),
        linked_account_id=uuid.UUID(savings["id"]),
        tenure_months=6,
    )
    with pytest.raises(Problem):
        svc.renew(
            owner,
            audit,
            terms_row,
            on=dt.date(2026, 11, 30),
            terms=no_principal,
            nickname=None,
            ctx=ctx,
        )


def test_without_the_default_categories_interest_and_penalties_are_still_posted(
    owner_client: APIClient, folks: dict[str, Any], savings: dict[str, Any]
) -> None:
    from pfm.ledger.infrastructure.models import Category

    Category.objects.filter(name__in=["Deposit interest", "Premature closure penalty"]).update(
        active=False
    )
    fd = open_fd(owner_client, folks, savings).json()
    url = f"/deposits/{fd['account']['id']}"
    assert (
        post(
            owner_client,
            url + "/interest-credits",
            {"date": "2026-11-20", "gross_interest": inr("100.00")},
        ).status_code
        == 201
    )
    done = post(
        owner_client,
        url + "/maturity",
        {
            "date": "2026-11-25",
            "payout": inr("99000.00"),
            "premature": True,
            "payout_account_id": savings["id"],
        },
    )
    assert done.status_code == 201, done.json()


def test_renewing_the_whole_balance_leaves_nothing_to_pay_out_and_a_zero_payout_is_all_penalty(
    owner_client: APIClient, folks: dict[str, Any], savings: dict[str, Any]
) -> None:
    fd = open_fd(owner_client, folks, savings).json()
    url = f"/deposits/{fd['account']['id']}"
    full = {"date": "2026-11-30", "terms": terms(savings, start_date="2026-11-30")}
    renewed = post(owner_client, url + "/renewal", full)
    assert renewed.status_code == 201 and balance(savings) == "100000.00"
    empty = open_fd(
        owner_client,
        folks,
        savings,
        nickname="Second",
        terms=terms(savings, start_date="2026-11-06"),
    ).json()
    gone = post(
        owner_client,
        f"/deposits/{empty['account']['id']}/maturity",
        {"date": "2026-11-20", "payout": inr("0.00"), "premature": True},
    )
    assert gone.status_code == 201, (
        gone.json()
    )  # nothing paid out: the whole balance is the penalty
    assert total("SYS-HOUSEHOLD-EXPENSES") == "100000.00" and balance(empty["account"]) == "0.00"
    closed = gone
    assert closed.status_code == 201
