"""T018: idempotency keys on creating POSTs (FR-036, research R9)."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]
from django.conf import settings

from pfm.common import clock as clock_module
from pfm.common.clock import FixedClock
from pfm.common.idempotency import IdempotencyKey
from pfm.ledger.infrastructure.models import LedgerAccount

pytestmark = pytest.mark.django_db
BODY = {"code": "AXIS-SAV", "name": "Axis Savings", "type": "asset", "currency": "INR"}
KEY = "test-key-0000000001"


def post(client: Any, body: dict[str, Any] = BODY, key: str | None = KEY) -> Any:
    headers = {"HTTP_IDEMPOTENCY_KEY": key} if key else {}
    return client.post("/api/v1/ledger-accounts", body, format="json", **headers)


def test_same_key_and_body_replays_the_stored_response(owner_client: Any) -> None:
    first, second = post(owner_client), post(owner_client)
    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert LedgerAccount.objects.filter(code="AXIS-SAV").count() == 1


def test_same_key_with_different_body_is_409(owner_client: Any) -> None:
    post(owner_client)
    response = post(owner_client, {**BODY, "name": "Different"})
    assert response.status_code == 409
    assert response.json()["code"] == "idempotency_key_reused"


def test_missing_key_is_400(owner_client: Any) -> None:
    response = post(owner_client, key=None)
    assert response.status_code == 400
    assert response.json()["code"] == "idempotency_key_required"


def test_expired_key_runs_again(owner_client: Any, fixed_clock: FixedClock) -> None:
    post(owner_client)
    clock_module.set_clock(FixedClock(fixed_clock.now() + dt.timedelta(hours=25)))
    response = post(owner_client, {**BODY, "code": "AXIS-2"})
    assert response.status_code == 201
    assert IdempotencyKey.objects.count() == 1


def test_concurrent_duplicate_replays_the_winner(
    owner_client: Any, monkeypatch: Any, fixed_clock: FixedClock
) -> None:
    """Both requests saw no key; the other one stored first, so this one replays its result."""
    from pfm.common import idempotency

    now = fixed_clock.now()
    IdempotencyKey.objects.create(
        key=KEY,
        request_fingerprint="x",
        response_status=201,
        response_body={"winner": True},
        created_at=now,
        expires_at=now + dt.timedelta(hours=24),
    )
    real_filter = IdempotencyKey.objects.filter

    class NothingYet:
        def first(self) -> None:
            return None

        def delete(self) -> None:
            return None

    calls = {"n": 0}

    def filter_(*args: Any, **kwargs: Any) -> Any:
        calls["n"] += 1
        return NothingYet() if calls["n"] <= 2 else real_filter(*args, **kwargs)

    monkeypatch.setattr(idempotency.IdempotencyKey.objects, "filter", filter_)
    response = post(owner_client)
    assert response.status_code == 201
    assert response.json() == {"winner": True}


def test_errors_are_not_stored(owner_client: Any) -> None:
    response = post(owner_client, {**BODY, "type": "nonsense"})
    assert response.status_code == 400
    assert IdempotencyKey.objects.count() == 0


def test_every_creating_post_in_the_contract_requires_the_header() -> None:
    path = settings.BASE_DIR.parent / "specs" / "001-ledger-core" / "contracts" / "openapi.yaml"
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))
    missing = []
    for route, item in spec["paths"].items():
        op = item.get("post")
        if not op:
            continue
        params = op.get("parameters", []) + item.get("parameters", [])
        refs = {p.get("$ref", "") for p in params}
        if "#/components/parameters/IdempotencyKey" not in refs:
            missing.append(route)
    assert missing == []
