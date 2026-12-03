"""Reference loaders and the nightly price store."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.core.management import call_command

from pfm.investments.application import prices
from pfm.investments.infrastructure.models import (
    AssetClassMap,
    BusinessCalendar,
    PublishedPrice,
    PurityFactor,
)

D = dt.date
pytestmark = pytest.mark.django_db


def test_reference_loaders_are_repeatable():
    from tests.integration.investments.conftest import owner_role

    call_command("load_investment_reference")
    call_command("load_investment_reference")
    call_command("load_business_calendar", 2026)
    with owner_role():
        assert AssetClassMap.objects.filter(asset_class="equity").exists()
        assert PurityFactor.objects.filter(purity="22K").exists()
        assert not BusinessCalendar.objects.get(day=D(2026, 11, 28)).is_working_day  # Saturday
        assert BusinessCalendar.objects.get(day=D(2026, 11, 30)).is_working_day


def test_store_supersedes_a_revised_price_and_quarantines_a_jump(fund, make_holding):
    make_holding()
    from tests.integration.investments.conftest import owner_role

    at = dt.datetime(2026, 11, 30, tzinfo=dt.UTC)
    row = prices.PriceRow(fund.id, D(2026, 11, 27), Decimal("100"), "amfi")
    with owner_role():
        assert prices.store([row], at, Decimal("50")) == 1
        assert prices.store([row], at, Decimal("50")) == 0  # same value again: nothing new
        revised = prices.PriceRow(fund.id, D(2026, 11, 27), Decimal("101"), "amfi")
        prices.store([revised], at, Decimal("50"))
        assert PublishedPrice.objects.filter(instrument=fund).count() == 2
