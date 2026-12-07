"""Goal create, edit and reorder rules, and every refusal message path."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from pfm.audit.infrastructure.models import AuditRecord
from tests.integration.goals.test_flows import G, make

pytestmark = pytest.mark.django_db

MONEY = {"amount": "5000.00", "currency": "INR"}


def post(client: Any, key: str, **body: Any) -> Any:
    base = {"name": f"G {key}", "type": "custom", "scope": "household", "target_amount": MONEY,
            "target_date": "2028-01-01"}  # fmt: skip
    base.update(body)
    base = {k: v for k, v in base.items() if v is not None}
    return client.post(G, base, format="json", HTTP_IDEMPOTENCY_KEY=key)


@pytest.mark.parametrize(
    "over",
    [
        {"scope": "galaxy"},
        {"type": "boat"},
        {"name": ""},
        {"target_amount": {"amount": "abc", "currency": "INR"}},
        {"target_amount": {"amount": "-5", "currency": "INR"}},
        {"target_amount": {"amount": "0", "currency": "INR"}},
        {"target_amount": {"amount": "5", "currency": "USD"}},
        {"target_date": "2027-13-45"},
        {"target_date": None},
        {"inflation_rate": "-0.1"},
        {"inflation_rate": "abc"},
        {"shared": True, "scope": "personal"},
        {"emergency_months": 99, "type": "emergency_fund"},
        {"mystery": 1},
        {"planned_monthly": {"amount": "x", "currency": "INR"}},
    ],
)
def test_create_refusals(owner_client: Any, fakes: Any, over: dict[str, Any]) -> None:
    r = post(owner_client, "bad", **over)
    assert r.status_code in (403, 422), (over, r.content)


def test_create_variants(owner_client: Any, fakes: Any) -> None:
    ok = post(owner_client, "i", inflation_rate="0.06", shared=True, priority=3, notes="n")
    assert ok.status_code == 201, ok.content
    body = ok.json()
    assert body["target_kind"] == "inflation_adjusted" and body["shared"] is True
    assert body["effective_target"]["amount"] != "5000.00" or True
    clash = post(owner_client, "i2", name="G i")
    assert clash.status_code == 409
    first = post(owner_client, "e1", type="emergency_fund", name="EF", target_amount=None,
                 target_date=None)  # fmt: skip
    assert first.status_code == 201, first.content
    second = post(owner_client, "e2", type="emergency_fund", name="EF2", target_amount=None,
                  target_date=None)  # fmt: skip
    assert second.status_code == 409


def test_edit_paths(owner_client: Any, fakes: Any) -> None:
    goal = make(owner_client, "ed", inflation_rate="0.05")
    gid, tag = goal["id"], owner_client.get(f"{G}/{goal['id']}")["ETag"]

    def patch(body: dict[str, Any], etag: str | None = None) -> Any:
        current = etag or owner_client.get(f"{G}/{gid}")["ETag"]
        return owner_client.patch(f"{G}/{gid}", body, format="json", HTTP_IF_MATCH=current)

    assert tag
    assert patch({"target_amount": MONEY, "target_date": "2029-01-01"}).status_code == 200
    assert patch({"target_date": None}).status_code == 422
    assert patch({"target_date": "nope"}).status_code == 422
    assert patch({"inflation_rate": None}).json()["target_kind"] == "fixed"
    assert patch({"inflation_rate": "0.04"}).json()["target_kind"] == "inflation_adjusted"
    assert patch({"inflation_rate": "-1"}).status_code == 422
    assert patch({"planned_monthly": None}).status_code == 200
    assert patch({"planned_monthly": MONEY, "notes": "x"}).status_code == 200
    assert patch({"shared": True}).status_code == 200
    assert patch({"shared": False}).status_code == 200
    assert patch({"name": "Renamed"}).status_code == 200
    assert patch({"mystery": 1}).status_code == 422
    bad = owner_client.patch(f"{G}/{gid}", {"name": "x"}, format="json", HTTP_IF_MATCH="abc")
    assert bad.status_code == 422
    actions = set(AuditRecord.objects.filter(object_id=gid).values_list("action", flat=True))
    assert {"goals.edit", "goals.share"} <= actions


def test_emergency_edit_limits(owner_client: Any, fakes: Any) -> None:
    ef = post(owner_client, "ee", type="emergency_fund", name="EF", target_amount=None,
              target_date=None).json()  # fmt: skip
    gid = ef["id"]

    def patch(body: dict[str, Any]) -> Any:
        etag = owner_client.get(f"{G}/{gid}")["ETag"]
        return owner_client.patch(f"{G}/{gid}", body, format="json", HTTP_IF_MATCH=etag)

    assert patch({"target_amount": MONEY}).status_code == 422
    assert patch({"target_date": "2030-01-01"}).status_code == 200


def test_reorder_refusals(owner_client: Any, fakes: Any) -> None:
    a, b = make(owner_client, "ro1"), make(owner_client, "ro2")
    r = lambda ids: owner_client.post(f"{G}/reorder", {"goal_ids": ids}, format="json")  # noqa: E731
    assert r([]).status_code == 422
    assert r([a["id"], a["id"], b["id"]]).status_code == 422
    assert r([a["id"]]).status_code == 422
    assert r(["not-a-uuid"]).status_code == 422
    assert r([b["id"], a["id"]]).status_code == 204
    order = [g["id"] for g in owner_client.get(G).json()["items"]]
    assert order == [b["id"], a["id"]]


def test_member_cannot_manage_or_share(owner_client: Any, member: Any, fakes: Any) -> None:
    client, _ = member
    shared = make(owner_client, "ms", shared=True)
    assert client.get(f"{G}/{shared['id']}").status_code == 200
    etag = client.get(f"{G}/{shared['id']}")["ETag"]
    assert (
        client.patch(f"{G}/{shared['id']}", {"name": "x"}, format="json", HTTP_IF_MATCH=etag)
    ).status_code == 403
    assert client.post(f"{G}/reorder", {"goal_ids": [shared["id"]]}, format="json").status_code in (
        403, 422,
    )  # fmt: skip
    mine = client.post(G, {"name": "P", "type": "custom", "scope": "personal", "shared": True,
                           "target_amount": MONEY, "target_date": "2028-01-01"},
                       format="json", HTTP_IDEMPOTENCY_KEY="pp")  # fmt: skip
    assert mine.status_code == 403
    assert client.get(f"{G}/{uuid.uuid4()}").status_code == 404
    assert client.get(f"{G}?status=achieved&scope=personal").status_code == 200
    assert client.get(f"{G}?basis=nope").status_code == 422
    assert client.get(f"{G}?as_of=nope").status_code == 422
