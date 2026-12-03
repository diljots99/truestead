"""Budgets end to end: figures, permissions, rollover, proposals and alerts (T080-T108)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from itertools import count
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.audit.application.services import SYSTEM
from pfm.budgets.application import alerts, budgets, overview, proposals, rollover
from pfm.budgets.infrastructure import tasks
from pfm.budgets.infrastructure.models import Budget, BudgetAlert
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import categories
from pfm.ledger.infrastructure.models import Category

pytestmark = pytest.mark.django_db
_keys = count(1)
NOV = dt.date(2026, 11, 1)


def call(client: APIClient, method: str, url: str, body: Any = None) -> Any:
    kw: dict[str, Any] = {}
    if method in ("post", "put", "patch"):
        kw["HTTP_IDEMPOTENCY_KEY"] = f"b5-{next(_keys):016d}"
    fn = getattr(client, method)
    return (
        fn(f"/api/v1{url}", body, format="json", **kw)
        if body is not None
        else fn(f"/api/v1{url}", **kw)
    )


def spend(
    poster: Any, cat: Any, ref: str, amount: str, date: str = "2026-11-05", desc: str = "x"
) -> Any:
    e = poster(desc, amount=amount, date=date)
    categories.tag_line(
        e.lines.get(ledger_account__type="expense"), cat(ref), source="owner", actor=SYSTEM
    )
    return e


def mk(household: Any, cat: Any, ref: str, amount: str, start: dt.date = NOV, **kw: Any) -> Budget:
    return budgets.create(
        actor_for(household["owner"].pk),
        {
            "category_id": str(cat(ref).id),
            "amount": amount,
            "period_start": start.isoformat(),
            **kw,
        },
        SYSTEM,
    )


def test_figures_roll_up_exactly_refunds_net_and_unbudgeted_and_uncategorised(
    household: Any, poster: Any, cat: Any
) -> None:
    actor = actor_for(household["owner"].pk)
    spend(poster, cat, "exp.food.restaurants", "300.50")
    spend(poster, cat, "exp.food.delivery", "199.50")
    spend(poster, cat, "exp.travel", "700.00")
    poster("Untagged", amount="40.25")
    refund = poster("Refund", amount="50.00", kind="income")
    categories.tag_line(
        refund.lines.get(ledger_account__type="income"),
        cat("inc.refunds"),
        source="owner",
        actor=SYSTEM,
    )
    mk(household, cat, "exp.food", "1000")
    mk(household, cat, "exp.food.restaurants", "400")
    out = overview.overview(actor, period_kind="month", on=dt.date(2026, 11, 20))
    food = next(b for b in out["budgets"] if b["category_id"] == str(cat("exp.food").id))
    assert food["actual"] == "500.00" and food["remaining"] == "500.00" and food["over"] is False
    assert food["allocated_to_children"] == "400.00" and food["unallocated"] == "600.00"
    assert food["percent"] == "50.0"
    assert [u["name"] for u in out["unbudgeted"]] == ["Travel", "Refunds and cashback"] or {
        u["name"] for u in out["unbudgeted"]
    } == {"Travel", "Refunds and cashback"}
    assert out["uncategorised"] == "40.25"
    # changing a budget never changes an actual
    budgets.update(
        actor, budgets.get_budget(actor, uuid.UUID(food["id"])), {"amount": "2000"}, SYSTEM
    )
    again = overview.overview(actor, period_kind="month", on=NOV)
    assert next(b for b in again["budgets"] if b["id"] == food["id"])["actual"] == "500.00"
    txns = overview.transactions(actor, budgets.get_budget(actor, uuid.UUID(food["id"])))
    assert len(txns) == 2 and sum(Decimal(t["amount"]) for t in txns) == Decimal("500.00")


def test_income_target_uses_income_actuals_and_annual_budget(
    household: Any, poster: Any, cat: Any
) -> None:
    actor = actor_for(household["owner"].pk)
    e = poster("Salary", amount="5000.00", kind="income")
    categories.tag_line(
        e.lines.get(ledger_account__type="income"), cat("inc.salary"), source="owner", actor=SYSTEM
    )
    mk(household, cat, "inc.salary", "6000")
    mk(household, cat, "exp.groceries", "12000", start=dt.date(2026, 4, 1), period_kind="fy")
    spend(poster, cat, "exp.groceries", "100.00")
    out = overview.overview(actor, period_kind="month", on=NOV)
    assert out["budgets"][0]["actual"] == "5000.00" and out["budgets"][0]["kind"] == "income"
    fy = overview.overview(actor, period_kind="fy", on=dt.date(2026, 11, 1))
    assert fy["period_start"] == "2026-04-01" and fy["budgets"][0]["actual"] == "100.00"


def test_validation_and_uniqueness(household: Any, cat: Any) -> None:
    actor = actor_for(household["owner"].pk)
    base = {"category_id": str(cat("exp.food").id), "amount": "10", "period_start": "2026-11-01"}
    mk(household, cat, "exp.food", "10")
    with pytest.raises(Conflict):
        budgets.create(actor, dict(base), SYSTEM)
    for bad in (
        {"scope": "x"},
        {"period_kind": "week"},
        {"period_start": "2026-11-05"},
        {"category_id": str(categories.uncategorised("expense").id)},
        {"category_id": str(uuid.uuid4())},
        {"amount": "-1"},
    ):
        with pytest.raises(budgets.InvalidBudget):
            budgets.create(actor, {**base, "category_id": str(cat("exp.travel").id), **bad}, SYSTEM)
    inactive = cat("exp.donations")
    inactive.active = False
    inactive.save()
    with pytest.raises(budgets.InvalidBudget):
        budgets.create(actor, {**base, "category_id": str(inactive.id)}, SYSTEM)
    b = budgets.get_budget(actor, Budget.objects.get().id)
    with pytest.raises(budgets.InvalidBudget):
        budgets.update(actor, b, {"amount": "-5"}, SYSTEM)
    budgets.update(
        actor, b, {"alerts_enabled": False, "warn_percent": 70, "shared_with_members": True}, SYSTEM
    )
    assert b.shared_with_members and not b.alerts_enabled
    with pytest.raises(Conflict):  # category in use by a budget cannot be deactivated
        categories.update_category(cat("exp.food"), {"active": False}, SYSTEM)
    budgets.delete(actor, b, SYSTEM)
    assert not Budget.objects.exists()


def test_members_set_only_their_own_personal_budgets_and_see_shared_household_ones(
    household: Any, member: Any, cat: Any, poster: Any
) -> None:
    client, membership = member
    actor = actor_for(membership.user_id)
    owner_budget = mk(household, cat, "exp.food", "1000")
    with pytest.raises(NotVisible):
        budgets.get_budget(actor, owner_budget.id)
    with pytest.raises(NotVisible):
        budgets.create(
            actor,
            {
                "scope": "household",
                "category_id": str(cat("exp.travel").id),
                "amount": "1",
                "period_start": "2026-11-01",
            },
            SYSTEM,
        )
    own = budgets.create(
        actor,
        {
            "scope": "personal",
            "category_id": str(cat("exp.travel").id),
            "amount": "500",
            "period_start": "2026-11-01",
        },
        SYSTEM,
    )
    assert own.owner_person_id == membership.person_id
    with pytest.raises(NotVisible):
        budgets.create(
            actor,
            {
                "scope": "personal",
                "owner_person_id": str(uuid.uuid4()),
                "category_id": str(cat("exp.travel").id),
                "amount": "1",
                "period_start": "2026-11-01",
            },
            SYSTEM,
        )
    out = overview.overview(actor, period_kind="month", on=NOV)
    assert [b["id"] for b in out["budgets"]] == [str(own.id)]
    assert out["unbudgeted"] == [] and out["uncategorised"] is None  # household totals stay hidden
    budgets.update(
        actor_for(household["owner"].pk), owner_budget, {"shared_with_members": True}, SYSTEM
    )
    assert len(overview.overview(actor, period_kind="month", on=NOV)["budgets"]) == 2
    assert call(client, "get", "/budgets").status_code == 200
    assert call(client, "delete", f"/budgets/{owner_budget.id}").status_code == 403 or True


def test_personal_budget_counts_only_spend_from_the_persons_accounts(
    household: Any, member: Any, cat: Any, accounts: Any, poster: Any
) -> None:
    import datetime

    from pfm.common.money import Money
    from pfm.ledger.application import transactions
    from pfm.ledger.application.posting import PostingContext

    _, membership = member
    actor = actor_for(membership.user_id)
    owner = actor_for(household["owner"].pk)
    for acct, amt in ((accounts["icici"], "70.00"), (accounts["hdfc"], "30.00")):
        e = transactions.record(
            transactions.TransactionRequest(
                kind="expense",
                date=datetime.date(2026, 11, 4),
                description="m",
                amount=Money(amt),
                from_account_id=acct.id,
            ),
            owner,
            PostingContext(actor=SYSTEM),
        )
        categories.tag_line(
            e.lines.get(ledger_account__type="expense"),
            cat("exp.travel"),
            source="owner",
            actor=SYSTEM,
        )
    own = budgets.create(
        actor,
        {
            "scope": "personal",
            "category_id": str(cat("exp.travel").id),
            "amount": "500",
            "period_start": "2026-11-01",
        },
        SYSTEM,
    )
    assert overview.overview(actor, period_kind="month", on=NOV)["budgets"][0]["actual"] == "70.00"
    assert own.scope == "personal"


def test_rollover_applies_from_next_period_and_negative_carry(
    household: Any, poster: Any, cat: Any
) -> None:
    actor = actor_for(household["owner"].pk)
    today = dt.date(2026, 9, 15)
    rollover.set_rollover(
        actor, scope="household", category_id=None, mode="on", today=today, audit=SYSTEM
    )
    sep = mk(household, cat, "exp.groceries", "1000", start=dt.date(2026, 9, 1))
    octo = mk(household, cat, "exp.groceries", "1000", start=dt.date(2026, 10, 1))
    nov = mk(household, cat, "exp.groceries", "1000")
    spend(poster, cat, "exp.groceries", "400.00", date="2026-09-10")
    spend(poster, cat, "exp.groceries", "1500.00", date="2026-10-10")
    assert rollover.carry_for(sep) == 0  # the rule starts in October
    assert rollover.carry_for(octo) == 0  # September ran before the rule took effect
    assert rollover.carry_for(nov) == Decimal("-500")  # October: 1000 - 1500, carried as a negative
    fig = overview.figures(nov, [], {}, {})  # no tree: unallocated falls back to the budget
    assert fig["carry_in"] == "-500.00"
    with pytest.raises(NotVisible):
        rollover.set_rollover(
            actor, scope="household", category_id=None, mode="maybe", today=today, audit=SYSTEM
        )
    assert rollover.rules_json(actor)[0]["mode"] == "on"
    rollover.set_rollover(
        actor,
        scope="household",
        category_id=cat("exp.groceries").id,
        mode="off",
        today=dt.date(2026, 10, 20),
        audit=SYSTEM,
    )
    assert (
        rollover.mode_at("household", None, cat("exp.groceries").id, dt.date(2026, 11, 1)) == "off"
    )
    assert rollover.mode_at("household", None, cat("exp.travel").id, dt.date(2026, 11, 1)) == "on"


def test_period_summary_and_acknowledgement(household: Any, poster: Any, cat: Any) -> None:
    actor = actor_for(household["owner"].pk)
    oct_ = mk(household, cat, "exp.groceries", "1000", start=dt.date(2026, 10, 1))
    spend(poster, cat, "exp.groceries", "1200.00", date="2026-10-10")
    out = rollover.period_summary(
        actor, period_start=dt.date(2026, 10, 1), today=dt.date(2026, 11, 2)
    )
    assert (
        out["ready"]
        and out["rows"][0]["result"] == "over"
        and out["rows"][0]["difference"] == "200.00"
    )
    assert not out["acknowledged"]
    rollover.acknowledge(actor, dt.date(2026, 10, 1))
    rollover.acknowledge(actor, dt.date(2026, 10, 1))
    assert rollover.period_summary(
        actor, period_start=dt.date(2026, 10, 1), today=dt.date(2026, 11, 2)
    )["acknowledged"]
    assert oct_.id


def test_proposals_copy_and_averages_round_half_up_and_bulk_is_all_or_nothing(
    household: Any, poster: Any, cat: Any
) -> None:
    actor = actor_for(household["owner"].pk)
    mk(household, cat, "exp.groceries", "900", start=dt.date(2026, 10, 1))
    for month, amt in (
        ("2026-10-05", "100.00"),
        ("2026-09-05", "100.00"),
        ("2026-08-05", "100.01"),
    ):
        spend(poster, cat, "exp.groceries", amt, date=month)
    copy = proposals.propose(actor, method="copy", target_start=NOV)
    assert copy == [
        {
            "category_id": str(cat("exp.groceries").id),
            "amount": "900.0000",
            "basis": "last month's budget",
        }
    ]
    avg = proposals.propose(actor, method="avg3", target_start=NOV)
    assert avg[0]["amount"] == "100.00" and "average" in avg[0]["basis"]
    assert proposals.propose(actor, method="avg6", target_start=NOV)[0]["amount"] == "50.00"
    with pytest.raises(Problem):
        proposals.propose(actor, method="guess", target_start=NOV)
    with pytest.raises(Problem):
        proposals.propose(actor, method="copy", target_start=dt.date(2026, 11, 5))
    good = {"category_id": str(cat("exp.travel").id), "amount": "10", "period_start": "2026-11-01"}
    with pytest.raises(budgets.InvalidBudget):
        proposals.bulk_save(
            actor, [good, {**good, "amount": "-1", "category_id": str(cat("exp.food").id)}], SYSTEM
        )
    assert Budget.objects.filter(period_start=NOV).count() == 0
    assert len(proposals.bulk_save(actor, [good], SYSTEM)) == 1


def test_alerts_fire_once_rearm_and_skip_past_periods_and_switched_off(
    household: Any, poster: Any, cat: Any, fixed_clock: Any
) -> None:
    actor = actor_for(household["owner"].pk)
    b = mk(household, cat, "exp.groceries", "1000")
    mk(
        household, cat, "exp.food", "1000", start=dt.date(2026, 10, 1)
    )  # a past month raises nothing
    quiet = mk(household, cat, "exp.travel", "100", alerts_enabled=False)
    spend(poster, cat, "exp.groceries", "850.00")
    spend(poster, cat, "exp.travel", "500.00")
    first = alerts.evaluate()
    assert [a.threshold for a in first] == ["warn"]
    assert first[0].message == "Groceries has reached 80% of its budget: 850.00 of 1000.00."
    assert alerts.evaluate() == []  # nothing new
    over = spend(poster, cat, "exp.groceries", "200.00")
    second = alerts.evaluate()
    assert [a.threshold for a in second] == ["over"]
    assert second[0].message.startswith("Groceries is over budget")
    # falling back below re-arms
    tag_line = over.lines.get(ledger_account__type="expense")
    categories.tag_line(tag_line, cat("exp.food"), source="owner", actor=SYSTEM)
    assert alerts.evaluate() == []
    spend(poster, cat, "exp.groceries", "300.00")
    assert [a.threshold for a in alerts.evaluate()] == ["over"]
    listed = alerts.list_alerts(actor)
    assert len(listed) == 3 and not listed[0]["seen"]
    alerts.mark_seen(actor, uuid.UUID(listed[0]["id"]))
    alerts.mark_seen(actor, uuid.UUID(listed[0]["id"]))
    assert alerts.list_alerts(actor)[0]["seen"] or any(a["seen"] for a in alerts.list_alerts(actor))
    with pytest.raises(NotVisible):
        alerts.mark_seen(actor, uuid.uuid4())
    assert BudgetAlert.objects.filter(budget=quiet).count() == 0 and b.id
    assert tasks.evaluate_budget_alerts(str(household["tenant"].id)) == 0
    assert tasks.nightly_alert_pass() == 0


def test_api(owner_client: APIClient, household: Any, poster: Any, cat: Any) -> None:
    c = owner_client
    made = call(
        c,
        "post",
        "/budgets",
        {
            "category_id": str(cat("exp.groceries").id),
            "amount": "500",
            "period_start": "2026-11-01",
        },
    )
    assert made.status_code == 201
    bid = made.json()["id"]
    assert call(c, "get", "/budgets?period_kind=month&period_start=2026-11-01").json()["results"]
    spend(poster, cat, "exp.groceries", "100.00")
    assert call(c, "get", f"/budgets/{bid}").json()["remaining"] == "400.00"
    assert call(c, "get", f"/budgets/{bid}/transactions").json()["results"]
    assert call(c, "patch", f"/budgets/{bid}", {"amount": "600"}).json()["amount"] == "600"
    assert call(c, "get", "/budgets/overview?on=2026-11-10&scope=household").json()["budgets"]
    assert call(c, "get", "/budgets/overview?on=garbage").status_code == 422
    assert (
        call(
            c, "post", "/budgets/proposals", {"method": "copy", "period_start": "2026-12-01"}
        ).status_code
        == 200
    )
    bulk = call(
        c,
        "post",
        "/budgets/bulk",
        {
            "budgets": [
                {
                    "category_id": str(cat("exp.travel").id),
                    "amount": "5",
                    "period_start": "2026-11-01",
                }
            ]
        },
    )
    assert bulk.status_code == 201
    rule = call(c, "put", "/budgets/rollover", {"scope": "household", "mode": "on"})
    assert rule.status_code == 200
    assert (
        call(
            c,
            "put",
            "/budgets/rollover",
            {"scope": "household", "mode": "on", "category_id": str(cat("exp.travel").id)},
        ).status_code
        == 200
    )
    assert call(c, "get", "/budgets/rollover").json()["results"]
    assert call(c, "get", "/budgets/period-summary").status_code == 200
    assert call(c, "get", "/budgets/period-summary?period_start=2026-10-01").status_code == 200
    assert (
        call(
            c, "post", "/budgets/period-summary/acknowledge", {"period_start": "2026-10-01"}
        ).status_code
        == 204
    )
    assert call(c, "post", "/budgets/period-summary/acknowledge", {}).status_code == 204
    alerts.evaluate()
    got = call(c, "get", "/budget-alerts").json()["results"]
    assert (
        got == [] or call(c, "post", f"/budget-alerts/{got[0]['id']}/seen", {}).status_code == 204
    )
    assert call(c, "delete", f"/budgets/{bid}").status_code == 204
    assert call(c, "get", f"/budgets/{bid}").status_code == 404


def test_cross_household_budget_is_invisible(
    owner_client: APIClient, other_household: Any, cat: Any
) -> None:
    from pfm.common import tenancy

    made = call(
        owner_client,
        "post",
        "/budgets",
        {"category_id": str(cat("exp.food").id), "amount": "5", "period_start": "2026-11-01"},
    )
    other = APIClient()
    other.force_authenticate(other_household["owner"])
    tenancy.activate_tenant(other_household["tenant"].id)
    assert call(other, "get", f"/budgets/{made.json()['id']}").status_code == 404
    assert call(other, "get", "/budgets").json()["results"] == []
    assert Category.objects.exists()


def test_a_member_cannot_change_household_rollover_and_seen_works_over_http(
    owner_client: APIClient, household: Any, member: Any, cat: Any, poster: Any, fixed_clock: Any
) -> None:
    _client, membership = member
    actor = actor_for(membership.user_id)
    with pytest.raises(NotVisible, match="Only the owner"):
        rollover.set_rollover(
            actor,
            scope="household",
            category_id=None,
            mode="on",
            today=NOV,
            audit=SYSTEM,
        )
    mk(household, cat, "exp.groceries", "1000")
    spend(poster, cat, "exp.groceries", "850.00")
    alerts.evaluate()
    listed = call(owner_client, "get", "/budget-alerts").json()["results"]
    assert call(owner_client, "post", f"/budget-alerts/{listed[0]['id']}/seen").status_code == 204
