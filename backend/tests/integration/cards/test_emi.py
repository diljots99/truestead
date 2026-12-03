"""T052, T053, T054, T110: EMI plans in the ledger, both presentations, mismatches, closing."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.accounts.application import accounts as account_service
from pfm.accounts.infrastructure import repositories
from pfm.audit.application.services import SYSTEM
from pfm.cards.application import dto, emi, owed, public
from pfm.cards.domain import emi as schedule_rules
from pfm.cards.infrastructure.models import (
    CardProfile,
    EmiInstalment,
    EmiPlan,
    EmiPrincipalMismatch,
)
from pfm.common.problems import Conflict
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import queries
from pfm.ledger.infrastructure.models import LedgerAccount
from tests.integration.cards.conftest import call, spend, summary, vault_document

pytestmark = pytest.mark.django_db
D = Decimal
TERMS = dto.PlanTerms(D("60000.00"), D("15"), 12)
ROWS = schedule_rules.schedule(D("60000.00"), D("15"), 12)


def statement(card: dict[str, Any], label: str, on: dt.date, **changes: Any) -> Any:
    s = summary(
        statement_date=on,
        due_date=on + dt.timedelta(days=20),
        opening=D("0"),
        purchases=D("0"),
        payments_credits=D("0"),
        total_due=changes.pop("total_due", D("0")),
        **changes,
    )
    return public.record_statement(
        uuid.UUID(card["id"]), s, dto.DocumentRef(vault_document(label)), []
    )


def instalment(n: int, remaining: Decimal | None = "auto", **extra: Any) -> dto.EmiInstalmentLine:  # type: ignore[assignment]
    row = ROWS[n - 1]
    return dto.EmiInstalmentLine(
        n,
        row.principal_part,
        row.interest_part,
        D("0"),
        row.remaining_after if remaining == "auto" else remaining,
        **extra,
    )


def balances(card: dict[str, Any], profile: CardProfile) -> tuple[Decimal, Decimal]:
    from pfm.ledger.application import accounts_port

    card_balance = accounts_port.balances([card["ledger_account_id"]], None)[
        uuid.UUID(card["ledger_account_id"])
    ].amount
    emi_balance = (
        accounts_port.balances([profile.emi_ledger_account_id], None)[
            profile.emi_ledger_account_id
        ].amount
        if profile.emi_ledger_account_id
        else D(0)
    )
    return card_balance, emi_balance


def balanced() -> bool:
    return all(
        t["net"] == "0.00"
        for t in queries.trial_balance(dt.date(2026, 11, 30))["totals_by_currency"]
    )


def expenses() -> Decimal:
    return queries.account_balance(LedgerAccount.objects.get(code="SYS-HOUSEHOLD-EXPENSES")).amount


def test_conversion_with_credit_counts_the_purchase_once(owner_client, card, profile) -> None:
    spend(owner_client, card, "2026-09-10", "60000.00", "Phone")
    spent = expenses()
    result = statement(
        card,
        "c",
        dt.date(2026, 9, 18),
        new_emi_conversions=D("60000.00"),
        emi_conversions=(dto.EmiConversionLine(TERMS, credit_shown=True),),
    )
    assert result.flags == ()
    profile.refresh_from_db()
    plan = EmiPlan.objects.get()
    assert (plan.conversion_posted, plan.origin, plan.fact_status, plan.instalment_amount) == (
        True,
        "statement",
        "verified",
        D("5415.50"),
    )
    assert balances(card, profile) == (D("0.00"), D("60000.00"))
    assert expenses() == spent  # SC-005: the conversion is neither income nor expense
    assert balanced()


def test_instalments_move_principal_back_and_interest_is_a_cost(
    owner_client, card, profile
) -> None:
    spend(owner_client, card, "2026-09-10", "60000.00", "Phone")
    statement(
        card, "c", dt.date(2026, 9, 18), emi_conversions=(dto.EmiConversionLine(TERMS, True),)
    )
    before = expenses()
    interest = spend(
        owner_client, card, "2026-10-18", str(ROWS[0].interest_part), "EMI interest instalment 1/12"
    )
    for n, on in ((1, dt.date(2026, 10, 18)), (2, dt.date(2026, 11, 18))):
        statement(
            card,
            f"i{n}",
            on,
            emis_billed=ROWS[n - 1].instalment,
            total_due=ROWS[n - 1].instalment,
            emi_instalments=(
                instalment(n, interest_entry_id=uuid.UUID(interest["id"]) if n == 1 else None),
            ),
        )
    profile.refresh_from_db()
    plan = EmiPlan.objects.get()
    left, status = emi.remaining(plan)
    assert (left, status) == (ROWS[1].remaining_after, "verified")
    card_balance, emi_balance = balances(card, profile)
    assert emi_balance == ROWS[1].remaining_after  # principal not yet billed
    assert card_balance == ROWS[0].principal_part + ROWS[1].principal_part + ROWS[0].interest_part
    assert expenses() == before + ROWS[0].interest_part  # only interest is spent
    detail = call(owner_client, "get", f"/cards/{card['id']}/emi-plans/{plan.id}").json()
    assert (
        detail["instalments_billed"],
        detail["instalments_remaining"],
        detail["principal_mismatch"],
    ) == (2, 10, None)
    assert balanced()
    # filing the same instalment again (a corrected statement) adds nothing
    statement(
        card,
        "i2b",
        dt.date(2026, 11, 18),
        emis_billed=ROWS[1].instalment,
        total_due=ROWS[1].instalment,
        emi_instalments=(instalment(2),),
    )
    assert EmiInstalment.objects.count() == 2


def test_issuer_remaining_principal_wins_and_the_difference_is_flagged(
    owner_client, card, profile
) -> None:
    statement(
        card, "c", dt.date(2026, 9, 18), emi_conversions=(dto.EmiConversionLine(TERMS, True),)
    )
    result = statement(
        card,
        "i1",
        dt.date(2026, 10, 18),
        emis_billed=ROWS[0].instalment,
        total_due=ROWS[0].instalment,
        emi_instalments=(instalment(1, remaining=D("55300.00")),),
    )
    assert result.flags == ("principal_mismatch",)
    plan = EmiPlan.objects.get()
    assert emi.remaining(plan) == (D("55300.00"), "verified")
    assert emi.computed_remaining(plan) == ROWS[0].remaining_after
    mismatch = EmiPrincipalMismatch.objects.get()
    assert (mismatch.computed_remaining, mismatch.issuer_remaining) == (
        ROWS[0].remaining_after,
        D("55300.00"),
    )
    shown = call(owner_client, "get", "/emi-plans").json()["results"][0]
    assert shown["principal_mismatch"]["issuer"]["amount"] == "55300.00"
    assert shown["computed_remaining_principal"]["amount"] == str(ROWS[0].remaining_after)
    assert plan.principal == D("60000.00")  # never adjusted


def test_memo_only_plan_counts_principal_as_derived_until_instalments_bill(
    owner_client, card, profile
) -> None:
    spend(owner_client, card, "2026-09-10", "60000.00", "Phone")
    statement(
        card,
        "c",
        dt.date(2026, 9, 18),
        emi_conversions=(dto.EmiConversionLine(TERMS, credit_shown=False),),
    )
    profile.refresh_from_db()
    plan = EmiPlan.objects.get()
    assert plan.conversion_posted is False and profile.emi_ledger_account_id is None
    split = owed.owed_as_of(
        profile, public.card_port.system_card(uuid.UUID(card["id"])), dt.date(2026, 11, 30)
    )
    assert (split.emi_unbilled, split.emi_derived, split.total) == (
        D("60000.00"),
        True,
        D("120000.00"),
    )
    statement(
        card,
        "i1",
        dt.date(2026, 10, 18),
        emis_billed=ROWS[0].instalment,
        total_due=ROWS[0].instalment,
        emi_instalments=(instalment(1, remaining=None),),
    )
    split = owed.owed_as_of(
        profile, public.card_port.system_card(uuid.UUID(card["id"])), dt.date(2026, 11, 30)
    )
    assert split.emi_unbilled == ROWS[0].remaining_after
    assert EmiInstalment.objects.get().principal_entry_id is None  # nothing posted in memo mode


def test_pre_closure_completes_the_plan_and_unblocks_closing(
    owner_client, card, profile, household
) -> None:
    statement(
        card, "c", dt.date(2026, 9, 18), emi_conversions=(dto.EmiConversionLine(TERMS, True),)
    )
    account = repositories.account_by_id(uuid.UUID(card["id"]))
    actor = actor_for(household["owner"].pk)
    with pytest.raises(Conflict) as refused:
        account_service.close_account(actor, SYSTEM, account, dt.date(2026, 11, 30))
    assert "EMI plan of 60000.0000" in str(refused.value) and "active" in str(refused.value)
    plan = EmiPlan.objects.get()
    pre = dto.EmiInstalmentLine(1, D("60000.00"), D("0"), D("0"), D("0"), pre_closure=True)
    result = statement(
        card,
        "p",
        dt.date(2026, 10, 18),
        emis_billed=D("60000.00"),
        total_due=D("60000.00"),
        emi_instalments=(pre,),
    )
    plan.refresh_from_db()
    assert plan.state == "completed" and result.flags == ()
    profile.refresh_from_db()
    assert balances(card, profile)[1] == D("0.00")
    account_service.close_account(actor, SYSTEM, account, dt.date(2026, 11, 30))
    with pytest.raises(Conflict):
        account_service.close_account(actor, SYSTEM, account, dt.date(2026, 11, 30))


def test_instalment_without_a_plan_is_flagged_and_more_than_the_plan_is_noted(
    owner_client, card, profile
) -> None:
    line = dto.EmiInstalmentLine(1, D("100.00"), D("10.00"), D("0"))
    assert statement(
        card,
        "x",
        dt.date(2026, 10, 18),
        emis_billed=D("110"),
        total_due=D("110"),
        emi_instalments=(line,),
    ).flags == ("emi_instalment_without_plan",)
    terms = dto.PlanTerms(D("1000.00"), None, None)
    big = dto.EmiInstalmentLine(1, D("1500.00"), D("0"), D("0"), plan_terms=terms)
    result = statement(
        card,
        "y",
        dt.date(2026, 11, 18),
        emis_billed=D("1500"),
        total_due=D("1500"),
        emi_instalments=(big,),
    )
    assert result.flags == ("emi_principal_exceeds_plan",)
    plan = EmiPlan.objects.get()
    assert (
        plan.state == "completed" and plan.origin == "statement" and plan.instalment_amount is None
    )
    known = dto.EmiInstalmentLine(1, D("1.00"), D("0"), D("0"), plan_id=uuid.uuid4())
    assert statement(
        card,
        "z",
        dt.date(2026, 11, 20),
        emis_billed=D("1"),
        total_due=D("1"),
        emi_instalments=(known,),
    ).flags == ("emi_instalment_without_plan",)


def test_owner_plans_over_the_api(owner_client, card, profile) -> None:
    url = f"/cards/{card['id']}/emi-plans"
    body = {
        "principal": {"amount": "12000.00", "currency": "INR"},
        "start_date": "2026-10-01",
        "annual_rate": "12",
        "tenure_months": 6,
    }
    made = call(owner_client, "post", url, body)
    assert made.status_code == 201, made.json()
    plan = made.json()
    assert (plan["origin"], plan["fact_status"], plan["remaining_principal_status"]) == (
        "owner",
        "derived",
        "derived",
    )
    assert plan["instalment_amount"]["amount"] == str(
        schedule_rules.monthly_instalment(D("12000"), D("12"), 6)
    )
    assert (
        call(
            owner_client, "post", url, {**body, "principal": {"amount": "0", "currency": "INR"}}
        ).status_code
        == 422
    )
    assert call(owner_client, "post", url, {**body, "tenure_months": 0}).status_code == 422
    assert call(owner_client, "post", url, {**body, "annual_rate": "-1"}).status_code == 422
    pre = call(owner_client, "post", f"{url}/{plan['id']}/pre-close")
    assert pre.status_code == 200 and pre.json()["state"] == "pre_closed"
    assert call(owner_client, "post", f"{url}/{plan['id']}/pre-close").status_code == 409
    assert call(owner_client, "get", f"{url}/{uuid.uuid4()}").status_code == 404
    assert len(call(owner_client, "get", url).json()["results"]) == 1
    assert call(owner_client, "get", "/emi-plans?state=completed").json()["results"] == []
    listed = public.list_emi_plans("pre_closed")
    assert [(p.source, p.remaining_principal, p.instalments_remaining) for p in listed] == [
        ("card", D("12000.00"), 6)
    ]
    assert public.list_emi_plans() == listed
    with pytest.raises(Conflict):
        emi._set_state(SYSTEM, EmiPlan.objects.get(), "pre_closed", "again")
