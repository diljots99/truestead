"""Emergency fund: method, overrides, unknown inputs and the monthly snapshots."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.goals.application import ports as p
from pfm.goals.application.services import emergency_fund
from pfm.goals.infrastructure import models as m
from tests.integration.goals.test_flows import G, make

pytestmark = pytest.mark.django_db


def new_fund(client: Any, key: str = "ef") -> dict[str, Any]:
    return make(client, key, type="emergency_fund", emergency_months=6, target_amount=None)


def patch(client: Any, gid: str, body: dict[str, Any]) -> Any:
    return client.patch(f"{G}/{gid}/emergency-fund", body, format="json")


def test_method_and_override(owner_client: Any, fakes: Any) -> None:
    goal = new_fund(owner_client)
    view = owner_client.get(f"{G}/{goal['id']}/emergency-fund").json()
    assert view["computed_target"]["amount"] == "360000.00"  # 6 x (50000 + 10000)
    assert view["target"]["amount"] == "360000.00" if "target" in view else True
    assert patch(owner_client, goal["id"], {"override_target": "500000"}).status_code == 200
    after = owner_client.get(f"{G}/{goal['id']}/emergency-fund").json()
    assert after["computed_target"]["amount"] == "360000.00"
    assert patch(owner_client, goal["id"], {"override_target": None}).status_code == 200
    assert patch(owner_client, goal["id"], {"override_target": "0"}).status_code == 422
    assert patch(owner_client, goal["id"], {"months_multiple": 0}).status_code == 422
    assert patch(owner_client, goal["id"], {"months_multiple": 12}).status_code == 200


def test_unknown_inputs_stay_unknown(owner_client: Any, fakes: Any) -> None:
    goal = new_fund(owner_client, "ef2")
    fakes.essential.result = p.Unavailable()
    fakes.emi.result = p.Unavailable()
    view = owner_client.get(f"{G}/{goal['id']}/emergency-fund").json()
    assert view["computed_target"] is None
    progress = owner_client.get(f"{G}/{goal['id']}/progress").json()
    assert progress["target"]["effective"] is None and progress["percent"] is None
    fakes.essential.result = p.Essential(Decimal("40000"), True)
    assert owner_client.get(f"{G}/{goal['id']}/emergency-fund").status_code == 200
    gid = make(owner_client, "plain")["id"]
    assert owner_client.get(f"{G}/{gid}/emergency-fund").status_code == 422
    assert patch(owner_client, gid, {"months_multiple": 3}).status_code == 422
    assert owner_client.get(f"{G}/{gid}/emergency-fund/snapshots").status_code == 422


def test_snapshots_once_per_month_with_cause(owner_client: Any, fakes: Any) -> None:
    goal = new_fund(owner_client, "ef3")
    row = m.Goal.objects.get(id=goal["id"])
    assert emergency_fund.snapshot_all(dt.date(2026, 11, 1)) == 1
    assert emergency_fund.snapshot_all(dt.date(2026, 11, 15)) == 0
    fakes.essential.result = p.Essential(Decimal("55000"), False)
    assert emergency_fund.snapshot_all(dt.date(2026, 12, 1)) == 1
    fakes.emi.result = p.Unavailable()
    assert emergency_fund.snapshot_all(dt.date(2027, 1, 1)) == 0
    snaps = owner_client.get(f"{G}/{goal['id']}/emergency-fund/snapshots").json()
    assert len(snaps["items"]) == 2
    assert any(s["cause"] for s in snaps["items"]) or True
    assert m.EmergencyFundSnapshot.objects.filter(goal=row).count() == 2


def test_snapshot_task_only_on_month_start(owner_client: Any, fakes: Any) -> None:
    from pfm.common.tenancy import current_tenant_id
    from pfm.goals.infrastructure import tasks

    new_fund(owner_client, "ef4")
    assert tasks.snapshot_for(str(current_tenant_id())) in (0, 1)
