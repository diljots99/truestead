"""T004: the synthetic fixture command adds five policies and reports a missing household."""

from __future__ import annotations

from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from pfm.insurance.infrastructure.models import Policy


def test_command_adds_five_policies(household: Any) -> None:
    out = StringIO()
    call_command("seed_f16_fixture", owner_email="owner@example.test", stdout=out)
    assert "Added 5" in out.getvalue()
    assert Policy.objects.count() == 5


def test_command_needs_a_household(db: None) -> None:
    with pytest.raises(CommandError):
        call_command("seed_f16_fixture", owner_email="nobody@example.test")
