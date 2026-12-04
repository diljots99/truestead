# ruff: noqa: F811
"""T012, T141: another household and a member without the link see nothing and change nothing."""

from __future__ import annotations

import uuid

import pytest
from rest_framework.test import APIClient

from pfm.common import tenancy
from tests.integration.obligations.conftest import (  # noqa: F401
    bank,
    call,
    folks,
    money,
    new_obligation,
    spend,
    terms,
)
from tests.integration.obligations.test_features_api import occs

pytestmark = pytest.mark.django_db


def test_another_household_sees_nothing_and_can_change_nothing(
    owner_client, folks, bank, household, other_household
) -> None:
    ob = new_obligation(owner_client, folks, payee="City Power")
    occ = occs(owner_client, ob["id"])[0]
    spend(owner_client, bank, "2026-11-30", "1200.00")
    match = call(owner_client, "get", f"/occurrences/{occ['id']}").json()["matches"][0]
    sub = call(
        owner_client,
        "post",
        "/subscriptions",
        {
            "provider": "Streamly",
            "price": money("199.00"),
            "status": "active",
            "terms": terms(folks, amount=money("199.00")),
        },
    ).json()
    oid, xid, mid, sid = ob["id"], occ["id"], match["id"], sub["id"]
    ghost = str(uuid.uuid4())
    stranger = APIClient()
    stranger.force_authenticate(other_household["owner"])
    with tenancy.tenant_context(other_household["tenant"].id):
        for lst in (
            "/upcoming",
            "/obligations",
            "/subscriptions",
            "/match-proposals",
            "/payment-credits",
            "/autopay-checks",
        ):
            r = call(stranger, "get", lst)
            assert r.status_code == 200, lst
            body = r.json()
            assert not (body["items"] if isinstance(body, dict) and "items" in body else body), lst
        cases = [
            ("get", f"/obligations/{oid}"),
            ("patch", f"/obligations/{oid}"),
            ("post", f"/obligations/{oid}/end"),
            ("get", f"/obligations/{oid}/occurrences"),
            ("get", f"/obligations/{oid}/duplicates"),
            ("get", f"/occurrences/{xid}"),
            ("post", f"/occurrences/{xid}/skip"),
            ("post", f"/occurrences/{xid}/waive"),
            ("post", f"/occurrences/{xid}/restore"),
            ("post", f"/occurrences/{xid}/matches"),
            ("delete", f"/matches/{mid}"),
            ("get", f"/subscriptions/{sid}"),
            ("patch", f"/subscriptions/{sid}"),
            ("post", f"/obligations/{oid}/mandates"),
            ("post", f"/obligations/{oid}/advance-coverage"),
            ("delete", f"/advance-coverage/{ghost}"),
            ("post", f"/subscription-alerts/{ghost}/answer"),
            ("post", f"/match-proposals/{ghost}/accept"),
            ("post", f"/payment-credits/{ghost}/assign"),
            ("post", f"/duplicate-candidates/{ghost}/merge"),
        ]
        for method, url in cases:
            r = call(stranger, method, url, {} if method != "get" else None)
            assert r.status_code in (400, 404, 422), (method, url, r.status_code)
    assert call(owner_client, "get", f"/obligations/{oid}").status_code == 200


def test_a_member_sees_only_what_they_answer_for(
    owner_client, folks, bank, member, accounts
) -> None:
    client, membership = member
    mine = new_obligation(
        owner_client,
        folks,
        payee="Mine",
        terms={"responsible_person_id": str(membership.person_id)},
    )
    theirs = new_obligation(owner_client, folks, payee="Owner Only")
    listed = {o["id"] for o in call(client, "get", "/obligations").json()["items"]}
    assert listed == {mine["id"]}
    assert call(client, "get", f"/obligations/{theirs['id']}").status_code == 404
    assert call(client, "get", f"/obligations/{mine['id']}").status_code == 200
    first = occs(owner_client, theirs["id"])[0]
    assert call(client, "get", f"/occurrences/{first['id']}").status_code == 404
    assert {o["obligation_id"] for o in call(client, "get", "/upcoming").json()["items"]} <= {
        mine["id"]
    }
