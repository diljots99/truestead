"""T112: every goal state change writes exactly one audit record."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from pfm.audit.infrastructure.models import AuditRecord
from tests.integration.goals.test_flows import G, make, owner_person

pytestmark = pytest.mark.django_db


def writes(call: Any) -> int:
    before = AuditRecord.objects.count()
    response = call()
    assert response.status_code in (200, 201, 204), response.content
    return AuditRecord.objects.count() - before


def test_each_change_writes_one_audit_record(owner_client: Any, fakes: Any) -> None:
    me = owner_person()
    acct = fakes.account("1000.00", shares={me: Decimal("1000")})
    held = fakes.account("1000.00", shares={me: Decimal("1000")})
    counts: dict[str, int] = {}
    body = {
        "name": "Audited", "type": "custom", "scope": "household",
        "target_amount": {"amount": "5000.00", "currency": "INR"}, "target_date": "2028-01-01",
    }  # fmt: skip
    created: dict[str, Any] = {}

    def create() -> Any:
        created["r"] = owner_client.post(G, body, format="json", HTTP_IDEMPOTENCY_KEY="a1")
        return created["r"]

    counts["create"] = writes(create)
    gid = created["r"].json()["id"]
    other = make(owner_client, "a2")["id"]
    counts["edit"] = writes(
        lambda: owner_client.patch(
            f"{G}/{gid}", {"name": "Audited again"}, format="json",
            HTTP_IF_MATCH=owner_client.get(f"{G}/{gid}")["ETag"],
        )
    )  # fmt: skip
    link = {"source_kind": "account", "source_id": str(acct)}
    counts["link"] = writes(
        lambda: owner_client.post(
            f"{G}/{gid}/sources", link, format="json", HTTP_IDEMPOTENCY_KEY="a3"
        )
    )
    source_id = owner_client.get(f"{G}/{gid}/sources").json()[0]["id"]
    counts["unlink"] = writes(lambda: owner_client.post(f"{G}/{gid}/sources/{source_id}/unlink"))
    earmark = {}

    def earmark_it() -> Any:
        earmark["r"] = owner_client.post(
            f"{G}/{gid}/earmarks", {"account_id": str(held), "amount": "100.00"},
            format="json", HTTP_IDEMPOTENCY_KEY="a4",
        )  # fmt: skip
        return earmark["r"]

    counts["earmark"] = writes(earmark_it)
    eid = earmark["r"].json()["id"]
    counts["earmark_change"] = writes(
        lambda: owner_client.post(
            f"{G}/{gid}/earmarks/{eid}/changes",
            {"amount_after": "50.00"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="a5",
        )
    )
    counts["reorder"] = writes(
        lambda: owner_client.post(
            f"{G}/reorder", {"goal_ids": [other, gid]}, format="json", HTTP_IDEMPOTENCY_KEY="a6"
        )
    )
    counts["abandon"] = writes(
        lambda: owner_client.post(f"{G}/{gid}/abandon", format="json", HTTP_IDEMPOTENCY_KEY="a7")
    )
    # one record per object changed: reorder moves two goals, abandon closes the goal and
    # releases its earmark
    assert counts == {
        "create": 1, "edit": 1, "link": 1, "unlink": 1, "earmark": 1, "earmark_change": 1,
        "reorder": 2, "abandon": 2,
    }, counts  # fmt: skip
