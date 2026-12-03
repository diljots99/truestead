"""T040: the seed command adds the five sample loans, and refuses without a household."""

from __future__ import annotations

from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from pfm.common import tenancy
from pfm.loans.infrastructure.models import Loan

pytestmark = pytest.mark.django_db


def test_seed_dev_loans(household: Any) -> None:
    out = StringIO()
    call_command("seed_dev_loans", owner_email="owner@example.test", stdout=out)
    tenancy.activate_tenant(household["tenant"].id)
    assert Loan.objects.count() == 5 and "Added 5" in out.getvalue()
    assert set(Loan.objects.values_list("kind", flat=True)) == {
        "home",
        "personal",
        "gold",
        "credit_line",
        "private_given",
    }


def test_seed_needs_a_household(household: Any) -> None:
    with pytest.raises(CommandError):
        call_command("seed_dev_loans", owner_email="nobody@example.test")
