"""T083: stored snapshot, request and result documents hold money as decimal strings only."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.optimizer.infrastructure.models import OptimizerAnalysis

pytestmark = pytest.mark.django_db


def numbers(node: Any, path: str = "") -> list[str]:
    """Paths of every JSON number (int or float) in a document; booleans are not numbers."""
    found: list[str] = []
    if isinstance(node, bool):
        return found
    if isinstance(node, (int, float)):
        found.append(path)
    elif isinstance(node, dict):
        for k, v in node.items():
            found += numbers(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            found += numbers(v, f"{path}[{i}]")
    return found


ALLOWED = (
    ".emergency.months",
    ".remaining_months",
    ".notice_days",
    ".emi_day",
    ".tenure_months",
    ".months_left",
    ".sequence",
)


def test_no_money_is_a_json_number(owner_client: APIClient, make_loan: Any) -> None:
    make_loan()
    for mode, extra in (
        ("lump_sum", {"amount": "100000"}),
        ("monthly_extra", {"monthly_extra": "5000"}),
    ):
        owner_client.post(
            "/api/v1/optimizer/analyses",
            {"title": mode, "request": {"mode": mode, **extra}},
            format="json",
            HTTP_IDEMPOTENCY_KEY=f"nf-{mode}",
        )
    rows = list(OptimizerAnalysis.objects.all())
    assert len(rows) == 2
    for row in rows:
        for name in ("snapshot", "request", "result"):
            bad = [p for p in numbers(getattr(row, name)) if not p.endswith(ALLOWED)]
            assert bad == [], (name, bad[:5])
