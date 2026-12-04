"""The fixture command builds the synthetic scenario and prints an overview."""

from __future__ import annotations

import io
import json
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from pfm.common.tenancy import current_tenant_id
from tests.integration.goals.test_flows import owner_person

pytestmark = pytest.mark.django_db


def test_seed_prints_overview(household: Any) -> None:
    out = io.StringIO()
    call_command(
        "seed_goals_fixture",
        tenant=str(current_tenant_id()),
        person=str(owner_person()),
        stdout=out,
    )
    data = json.loads(out.getvalue())
    assert data


def test_bad_arguments(household: Any) -> None:
    with pytest.raises(CommandError):
        call_command("seed_goals_fixture", tenant="x", person="y")
    with pytest.raises(CommandError):
        call_command(
            "seed_goals_fixture", tenant=str(current_tenant_id()), person=str(owner_person()),
            file="nope.json",
        )  # fmt: skip
