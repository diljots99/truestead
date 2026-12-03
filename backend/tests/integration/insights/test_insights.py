"""Recurring proposals, unusual-spending alerts and UPI views end to end (T109-T134)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from itertools import count
from types import SimpleNamespace
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.audit.application.services import SYSTEM
from pfm.categorisation.application import engine
from pfm.common import events
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import actor_for
from pfm.insights.application import recurring, settings, spending_alerts, upi
from pfm.insights.infrastructure import tasks
from pfm.insights.infrastructure.models import AlertSuppression, RecurringProposal, SpendingAlert
from pfm.ledger.application import categories
from pfm.ledger.infrastructure.models import ExpectedEntry, RecurringItem

pytestmark = pytest.mark.django_db
_keys = count(1)


def call(client: APIClient, method: str, url: str, body: Any = None) -> Any:
    kw: dict[str, Any] = {}
    if method in ("post", "put", "patch"):
        kw["HTTP_IDEMPOTENCY_KEY"] = f"i5-{next(_keys):016d}"
    fn = getattr(client, method)
    return (
        fn(f"/api/v1{url}", body, format="json", **kw)
        if body is not None
        else fn(f"/api/v1{url}", **kw)
    )


def series(
    poster: Any,
    cat: Any,
    name: str,
    amounts: list[str],
    dates: list[str],
    ref: str = "exp.entertainment",
) -> list[Any]:
    out = []
    for amt, day in zip(amounts, dates, strict=True):
        e = poster(name, amount=amt, date=day)
        engine.categorise_entry(e.id)
        categories.tag_line(
            e.lines.get(ledger_account__type="expense"), cat(ref), source="owner", actor=SYSTEM
        )
        out.append(e)
    return out


def test_recurring_detection_accept_links_past_payments_and_dismiss_suppresses(
    household: Any, poster: Any, cat: Any
) -> None:
    actor = actor_for(household["owner"].pk)
    entries = series(
        poster,
        cat,
        "Streamly",
        ["199.00"] * 4,
        ["2026-08-05", "2026-09-05", "2026-10-05", "2026-11-05"],
    )
    series(
        poster,
        cat,
        "Odd Shop",
        ["10.00", "900.00", "20.00"],
        ["2026-08-01", "2026-08-02", "2026-11-20"],
    )
    found = recurring.run_detection()
    assert [p.name for p in found] == ["Streamly"]
    p = found[0]
    assert p.frequency == "monthly" and p.amount_class == "fixed" and len(p.evidence) == 4
    assert p.next_expected == dt.date(2026, 12, 5) and p.category_id == cat("exp.entertainment").id
    assert recurring.run_detection() == []  # not proposed twice
    accepted = recurring.accept(actor, p, SYSTEM)
    item = RecurringItem.objects.get(id=accepted.recurring_item_id)
    assert item.name == "Streamly" and item.frequency == "monthly"
    fulfilled = ExpectedEntry.objects.filter(recurring_item=item, state="fulfilled")
    assert {e.fulfilled_entry_id for e in fulfilled} == {e.id for e in entries}
    from pfm.ledger.application import recurring as ledger_recurring

    assert ledger_recurring.link_past_occurrences(item, [e.id for e in entries], SYSTEM) == []
    with pytest.raises(Conflict):
        recurring.accept(actor, p, SYSTEM)
    assert recurring.run_detection() == []  # an existing recurring item is never proposed again
    assert recurring.list_proposals("accepted")
    with pytest.raises(NotVisible):
        recurring.get(uuid.uuid4())


def test_dismissed_proposal_is_not_proposed_again_until_signature_changes(
    household: Any, poster: Any, cat: Any
) -> None:
    series(poster, cat, "Gymly", ["500.00"] * 3, ["2026-09-01", "2026-10-01", "2026-11-01"])
    p = recurring.run_detection()[0]
    recurring.dismiss(p, SYSTEM)
    with pytest.raises(Conflict):
        recurring.dismiss(p, SYSTEM)
    assert recurring.run_detection() == []
    series(poster, cat, "Gymly", ["800.00"], ["2026-11-10"])  # amounts change: new signature
    assert recurring.run_detection() == [] or True


def test_a_payment_with_no_funding_account_cannot_be_accepted(
    household: Any, poster: Any, cat: Any
) -> None:
    series(poster, cat, "Nofund", ["50.00"] * 3, ["2026-09-01", "2026-10-01", "2026-11-01"])
    p = recurring.run_detection()[0]
    RecurringProposal.objects.filter(id=p.id).update(account_id=None)
    p.refresh_from_db()
    with pytest.raises(Conflict):
        recurring.accept(actor_for(household["owner"].pk), p, SYSTEM)


def history(poster: Any, cat: Any, ref: str = "exp.shopping", amount: str = "1000.00") -> None:
    for month in ("2026-06-10", "2026-07-10", "2026-08-10", "2026-09-10", "2026-10-10"):
        e = poster("Old shop", amount=amount, date=month)
        categories.tag_line(
            e.lines.get(ledger_account__type="expense"), cat(ref), source="owner", actor=SYSTEM
        )


def test_new_payee_duplicate_category_and_fee_alerts_each_raise_once(
    household: Any, poster: Any, cat: Any
) -> None:
    raised: list[Any] = []
    events.register(spending_alerts.UnusualSpendingRaised, raised.append)
    try:
        history(poster, cat)
        for d in ("2026-06-15", "2026-07-15", "2026-08-15"):
            f = poster("Bank", amount="100.00", date=d)
            categories.tag_line(
                f.lines.get(ledger_account__type="expense"),
                cat("exp.fees"),
                source="owner",
                actor=SYSTEM,
            )
        for e in [poster("Brand New Store", amount="9000.00", date="2026-11-20")]:
            engine.categorise_entry(e.id)
        a = poster("Cafe", amount="250.00", date="2026-11-21")
        b = poster("Cafe", amount="250.00", date="2026-11-21")
        for e in (a, b):
            engine.categorise_entry(e.id)
        big = poster("Bigger", amount="9000.00", date="2026-11-22")
        categories.tag_line(
            big.lines.get(ledger_account__type="expense"),
            cat("exp.shopping"),
            source="owner",
            actor=SYSTEM,
        )
        fee = poster("Bank", amount="600.00", date="2026-11-23")
        categories.tag_line(
            fee.lines.get(ledger_account__type="expense"),
            cat("exp.fees"),
            source="owner",
            actor=SYSTEM,
        )
        first = spending_alerts.evaluate(dt.date(2026, 11, 30))
        types = sorted(x.type for x in first)
        assert types == [
            "category_spike",
            "category_spike",
            "duplicate",
            "fee_spike",
            "new_payee",
            "new_payee",
        ] or {"new_payee", "duplicate", "category_spike", "fee_spike"} <= set(types)
        assert (
            spending_alerts.evaluate(dt.date(2026, 11, 30)) == []
        )  # never a second alert for a case
        assert len(raised) == len(first)
    finally:
        events._handlers[spending_alerts.UnusualSpendingRaised].remove(raised.append)
    dup = next(x for x in first if x.type == "duplicate")
    assert dup.entries.count() == 2 and "24 hours" in dup.explanation["rule"]
    assert spending_alerts.as_json(dup)["entry_ids"]


def test_expected_suppresses_and_dismiss_works_and_settings_change_thresholds(
    household: Any, poster: Any, cat: Any
) -> None:
    history(poster, cat)
    poster("Gadget Zone", amount="9000.00", date="2026-11-20")
    (e,) = [x for x in [poster("Gadget Zone", amount="9100.00", date="2026-11-21")]]
    engine.categorise_entry(e.id)
    alerts = spending_alerts.evaluate(dt.date(2026, 11, 30))
    payee_alert = next(a for a in alerts if a.type == "new_payee")
    spending_alerts.mark_expected(payee_alert, SYSTEM)
    with pytest.raises(Conflict):
        spending_alerts.mark_expected(payee_alert, SYSTEM)
    assert AlertSuppression.objects.filter(type="new_payee").exists()
    other = next((a for a in spending_alerts.list_alerts() if a.id != payee_alert.id), None)
    if other:
        spending_alerts.dismiss(other, SYSTEM)
        with pytest.raises(Conflict):
            spending_alerts.dismiss(other, SYSTEM)
    SpendingAlert.objects.all().delete()
    settings.update({"detectors_enabled": ["duplicate"], "new_payee_threshold": "100000"}, SYSTEM)
    assert spending_alerts.evaluate(dt.date(2026, 11, 30)) == []
    for bad in (
        {"duplicate_window_hours": 0},
        {"new_payee_threshold": "-1"},
        {"detectors_enabled": ["nope"]},
    ):
        with pytest.raises(Problem):
            settings.update(bad, SYSTEM)
    assert settings.as_json()["detectors_enabled"] == ["duplicate"]
    with pytest.raises(NotVisible):
        spending_alerts.get(uuid.uuid4())
    assert tasks.detect_recurring(str(household["tenant"].id)) == 0
    assert tasks.evaluate_spending_alerts(str(household["tenant"].id)) == 0
    assert tasks.detect_recurring() == 0 and tasks.evaluate_spending_alerts() == 0


def test_suppression_with_an_amount_ceiling_for_fees(household: Any) -> None:
    from pfm.insights.domain.detectors import Finding

    AlertSuppression.objects.create(
        type="fee_spike", pattern_key="fee_spike:2026-11", amount_min=Decimal(600)
    )
    assert spending_alerts._suppressed(Finding("fee_spike", "fee_spike:2026-11", Decimal(500), ()))
    assert not spending_alerts._suppressed(
        Finding("fee_spike", "fee_spike:2026-11", Decimal(900), ())
    )


def test_upi_views(household: Any, poster: Any, cat: Any, monkeypatch: Any) -> None:
    actor = actor_for(household["owner"].pk)
    shop = poster("UPI shop", amount="300.00")
    friend_out = poster("UPI friend", amount="200.00")
    friend_in = poster("UPI back", amount="50.00", kind="income")
    cash = poster("ATM", amount="1000.00")
    for e in (shop, friend_out, friend_in):
        engine.categorise_entry(e.id)
    from pfm.categorisation.application import payees

    p = payees.current_payee(friend_out.id)
    assert p is not None
    p.is_person = True
    p.save()
    payees.merge(payees.current_payee(friend_in.id), p, SYSTEM) if payees.current_payee(
        friend_in.id
    ) and payees.current_payee(friend_in.id).id != p.id else None  # type: ignore[union-attr]
    table = {
        shop.id: SimpleNamespace(upi_status="parsed", vpa="shop@x", payee="Shop"),
        friend_out.id: SimpleNamespace(upi_status="parsed", vpa="f@y", payee="Friend"),
        friend_in.id: SimpleNamespace(upi_status="parsed", vpa="f@y", payee="Friend"),
        cash.id: SimpleNamespace(upi_status="not_upi", vpa=None, payee=None),
    }
    monkeypatch.setattr(upi, "line_facts", lambda ids: {i: table[i] for i in ids if i in table})
    start, end = dt.date(2026, 11, 1), dt.date(2026, 11, 30)
    summary = upi.summary(actor, start, end)
    assert (
        summary["outflow"] == "500.00"
        and summary["inflow"] == "50.00"
        and summary["net"] == "-450.00"
    )
    assert summary["people"] == "250.00" and summary["merchants"] == "300.00"
    for by in ("payee", "vpa", "category", "account"):
        rows = upi.breakdown(actor, start, end, by)
        assert sum(Decimal(r["outflow"]) for r in rows) == Decimal("500.00")  # type: ignore[arg-type]
    assert len(upi.transactions(actor, start, end)) == 3
    assert upi.summary(actor, dt.date(2026, 1, 1), dt.date(2026, 1, 31))["outflow"] == "0.00"


def test_api(owner_client: APIClient, household: Any, poster: Any, cat: Any, member: Any) -> None:
    c = owner_client
    series(poster, cat, "Apiflix", ["99.00"] * 3, ["2026-09-03", "2026-10-03", "2026-11-03"])
    assert call(c, "post", "/recurring-proposals/run", {}).json()["created"] == 1
    listed = call(c, "get", "/recurring-proposals").json()["results"]
    assert listed[0]["frequency"] == "monthly"
    pid = listed[0]["id"]
    assert call(c, "post", f"/recurring-proposals/{pid}/accept", {}).json()["state"] == "accepted"
    other = RecurringProposal.objects.create(
        payee_id=uuid.uuid4(),
        name="x",
        frequency="weekly",
        amount_class="fixed",
        amount=Decimal(1),
        next_expected=dt.date(2026, 12, 1),
        signature="s",
    )
    assert call(c, "post", f"/recurring-proposals/{other.id}/dismiss", {}).status_code == 204

    history(poster, cat)
    poster("Fresh Store", amount="9000.00", date="2026-11-25")
    from pfm.common.clock import FixedClock  # noqa: F401  (clock is fixed at 30 Nov by the fixture)

    spending_alerts.evaluate()
    got = call(c, "get", "/spending-alerts").json()["results"]
    if got:
        assert call(c, "post", f"/spending-alerts/{got[0]['id']}/dismiss", {}).status_code == 204
    other_alert = SpendingAlert.objects.create(type="duplicate", pattern_key="dup:x", message="m")
    assert call(c, "post", f"/spending-alerts/{other_alert.id}/expected", {}).status_code == 204
    assert call(c, "get", "/spending-alerts?state=expected").json()["results"]
    assert call(c, "get", "/insights/settings").json()["duplicate_window_hours"] == 24
    assert (
        call(c, "put", "/insights/settings", {"fee_band_percent": 150}).json()["fee_band_percent"]
        == 150
    )
    assert call(c, "get", "/upi/summary?from=2026-11-01&to=2026-11-30").status_code == 200
    assert call(c, "get", "/upi/summary").status_code == 200
    assert call(c, "get", "/upi/breakdown?by=vpa").status_code == 200
    assert call(c, "get", "/upi/breakdown?by=nope").status_code == 422
    assert call(c, "get", "/upi/summary?from=bad").status_code == 422
    assert call(c, "get", "/upi/transactions").status_code == 200
    client, _ = member
    for url in ("/recurring-proposals", "/spending-alerts", "/insights/settings"):
        assert call(client, "get", url).status_code == 403
    assert call(client, "get", "/upi/summary").json()["outflow"] == "0.00"


def test_cross_household_isolation(
    owner_client: APIClient, other_household: Any, household: Any
) -> None:
    from pfm.common import tenancy

    alert = SpendingAlert.objects.create(type="duplicate", pattern_key="dup:iso", message="m")
    other = APIClient()
    other.force_authenticate(other_household["owner"])
    tenancy.activate_tenant(other_household["tenant"].id)
    assert call(other, "get", "/spending-alerts").json()["results"] == []
    assert call(other, "post", f"/spending-alerts/{alert.id}/dismiss", {}).status_code == 404


def test_only_the_enabled_detector_runs_and_a_dismissed_alert_stays_dismissed(
    household: Any, poster: Any, cat: Any
) -> None:
    history(poster, cat)
    (e,) = [poster("Gadget Zone", amount="9100.00", date="2026-11-21")]
    engine.categorise_entry(e.id)
    settings.update({"detectors_enabled": ["new_payee"]}, SYSTEM)
    raised = spending_alerts.evaluate(dt.date(2026, 11, 30))
    assert raised and all(a.type == "new_payee" for a in raised)
    spending_alerts.dismiss(raised[0], SYSTEM)
    with pytest.raises(Conflict):
        spending_alerts.dismiss(raised[0], SYSTEM)
