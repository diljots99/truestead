"""T029, T040, T069, T085, T099, T112, T122, T132: the 008 contract and the served API agree.

Every operation promised by contracts/openapi.yaml is served, and every served F08 operation is
promised: the contract is written first (constitution VIII).
"""

from __future__ import annotations

import pytest
from drf_spectacular.generators import SchemaGenerator

from tests.contract.test_schema import contract, normalise, operations

F08_PREFIXES = (
    "/upcoming",
    "/obligations",
    "/duplicate-candidates",
    "/occurrences",
    "/matches",
    "/match-proposals",
    "/payment-credits",
    "/bill-payments",
    "/advance-coverage",
    "/mandates",
    "/autopay-checks",
    "/subscriptions",
    "/subscription-alerts",
    "/settings/obligations",
    "/reminder-rules",
    "/me/notification-settings",
    "/me/channels",
    "/me/web-push-subscription",
    "/me/alerts",
    "/me/delivery-history",
    "/notification-health",
    "/connector",
)


@pytest.fixture(scope="module")
def served() -> set[tuple[str, str]]:
    live = SchemaGenerator().get_schema(request=None, public=True)
    return operations(live)


def test_every_promised_operation_is_served(served) -> None:
    promised = operations(contract("008-bills-obligations"))
    assert promised
    assert promised - served == set()


def test_every_served_f08_operation_is_promised(served) -> None:
    promised = operations(contract("008-bills-obligations"))
    ours = {op for op in served if op[0].startswith(F08_PREFIXES)}
    assert ours - promised == set()


def test_paths_normalise() -> None:
    assert normalise("/api/v1/occurrences/{occurrenceId}/bill") == "/occurrences/{}/bill"
