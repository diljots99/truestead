"""Integration test for `seed_dev_household --with-forecast-history` (T121)."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError

from pfm.accounts.infrastructure.models import FinancialAccount
from pfm.common.tenancy import tenant_context
from pfm.forecast.application import ports, runs
from pfm.forecast.infrastructure import models
from pfm.identity.application.membership import user_tenant_id
from pfm.identity.infrastructure.management.commands.seed_dev_household import OWNER_EMAIL

pytestmark = pytest.mark.django_db


def test_seed_dev_household_without_forecast_flag(settings: Any, tmp_path: Path) -> None:
    settings.BASE_DIR = tmp_path / "backend"
    out = io.StringIO()
    call_command("seed_dev_household", stdout=out)
    assert "Household created." in out.getvalue()
    assert (tmp_path / ".env.dev-users").exists()
    owner = get_user_model().objects.get(email=OWNER_EMAIL)
    tenant_id = user_tenant_id(owner.pk)
    assert tenant_id is not None
    with tenant_context(tenant_id):
        assert models.ForecastRun.objects.count() == 0

    with pytest.raises(CommandError, match="already exists"):
        call_command("seed_dev_household")


def test_seed_dev_household_with_forecast_history(settings: Any, tmp_path: Path) -> None:
    settings.BASE_DIR = tmp_path / "backend"
    ports.set_ports(None)
    out = io.StringIO()
    call_command("seed_dev_household", "--with-forecast-history", stdout=out)
    assert "Household created." in out.getvalue()

    owner = get_user_model().objects.get(email=OWNER_EMAIL)
    tenant_id = user_tenant_id(owner.pk)
    assert tenant_id is not None
    with tenant_context(tenant_id):
        assert FinancialAccount.objects.count() == 3
        run = runs.current()
        assert run.role == "current"
        assert runs.matches(run)
        flags = list(models.BalanceFlag.objects.filter(state="open", kind="negative"))
        assert len(flags) == 1
        assert flags[0].cause_label == "Annual insurance premium"
        assert flags[0].suggestion is not None
