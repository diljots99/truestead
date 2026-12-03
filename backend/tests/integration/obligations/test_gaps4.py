"""Autopay with a healthy balance, unreachable people, yearly subscriptions, API patch."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as Dec

import pytest

from pfm.notifications.infrastructure.models import Alert, Notification
from pfm.obligations.application import autopay_check
from tests.fakes.providers import FakeBalances, balances
from tests.integration.obligations.conftest import call, money, new_obligation, terms
from tests.integration.obligations.test_features_api import occs

pytestmark = pytest.mark.django_db
D = dt.date


def emi(client, folks, bank, person):
    return call(
        client,
        "post",
        "/obligations",
        {
            "kind": "emi",
            "payee_label": "Car EMI",
            "terms": terms(
                folks,
                amount=money("30000.00"),
                payment_method="nach",
                anchor_date="2026-12-02",
                paying_account_id=bank["id"],
                responsible_person_id=str(person),
            ),
        },
    )


def test_autopay_with_enough_money_warns_nobody_and_skips_unreachable(
    owner_client, folks, bank
) -> None:
    assert emi(owner_client, folks, bank, folks["owner"]).status_code == 201
    fake = FakeBalances()
    fake.set(uuid.UUID(bank["id"]), Dec("90000.00"), D(2026, 11, 29))
    with balances(fake):
        assert autopay_check.run_daily(D(2026, 11, 30)) == 0
    fake.set(uuid.UUID(bank["id"]), Dec("1.00"), D(2026, 11, 29))
    with balances(fake):
        assert autopay_check.run_daily(D(2026, 11, 30)) >= 1  # owner reached
    assert Alert.objects.filter(alert_type="low_balance").count() >= 1


def test_unreachable_responsible_person_tells_the_owner_once(owner_client, folks, bank) -> None:
    new_obligation(
        owner_client,
        folks,
        payee="Mother's Rates",
        terms={"responsible_person_id": str(folks["mother"])},
    )
    notes = Notification.objects.filter(title__startswith="Nobody can be reminded")
    assert notes.count() == 1
    fake = FakeBalances()
    fake.set(uuid.UUID(bank["id"]), Dec("1.00"), D(2026, 11, 29))
    emi(owner_client, folks, bank, folks["mother"])
    with balances(fake):
        assert autopay_check.run_daily(D(2026, 11, 30)) >= 1


def test_yearly_subscription_and_patch_without_new_terms(owner_client, folks) -> None:
    r = call(
        owner_client,
        "post",
        "/subscriptions",
        {
            "provider": "Yearly TV",
            "price": money("1200.00"),
            "status": "active",
            "terms": terms(
                folks, amount=money("1200.00"), schedule_kind="yearly", anchor_date="2027-02-01"
            ),
        },
    )
    assert r.status_code == 201, r.json()
    ob = call(owner_client, "get", f"/obligations/{r.json()['obligation_id']}").json()
    patched = call(owner_client, "patch", f"/obligations/{ob['id']}", {"property_label": "Flat"})
    assert patched.status_code == 200 and patched.json()["property_label"] == "Flat"
    assert occs(owner_client, ob["id"])
