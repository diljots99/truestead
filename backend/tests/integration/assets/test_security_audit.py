"""FR-020 audit, FR-021 isolation, identifiers never exposed, members' limits, triggers."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from typing import Any

import pytest
from django.db import DatabaseError, connection, transaction
from rest_framework.test import APIClient

from pfm.assets.infrastructure.models import (
    Asset,
    AssetHoldingShare,
    AssetHoldingVersion,
    AssetPurchaseLink,
    AssetValuation,
)
from pfm.audit.infrastructure.models import AuditRecord
from pfm.common import tenancy
from tests.integration.assets.conftest import Api, inr

pytestmark = pytest.mark.django_db


def actions() -> set[tuple[str, str]]:
    return set(AuditRecord.objects.values_list("action", "object_type"))


def test_every_change_writes_an_audit_record(api: Api, make_asset: Any, spend: Any) -> None:
    asset = make_asset("60000.00", serial_number="SERIAL-99887766")
    aid = asset["id"]
    cover = api.post(
        f"/assets/{aid}/covers",
        {"kind": "amc", "provider": "V", "start_date": "2026-11-10", "end_date": "2027-11-09"},
    ).json()
    api.post(f"/covers/{cover['id']}/visits", {"visit_date": "2027-01-01"})
    claim = api.post(f"/assets/{aid}/claims", {"issue": "Noise"}).json()
    api.post(f"/claims/{claim['id']}/events", {"status": "resolved"})
    api.post(
        f"/assets/{aid}/valuations",
        {"value": "1", "method": "owner_valuation", "source": "me", "value_date": "2026-11-20"},
    )
    api.get(f"/assets/{aid}/research-brief")
    api.post(f"/assets/{aid}/disposal", {"type": "written_off"})
    seen = actions()
    for expected in [
        ("create", "asset"),
        ("capitalise", "journal_entry"),
        ("record", "asset_holding"),
        ("create", "asset_cover"),
        ("record", "asset_amc_visit"),
        ("create", "asset_claim"),
        ("record", "asset_claim_event"),
        ("record", "asset_valuation"),
        ("brief", "asset"),
        ("record", "asset_disposal"),
    ]:
        assert expected in seen, expected


def test_no_identifier_beyond_last_four_anywhere(api: Api, make_asset: Any) -> None:
    secret = "SERIAL-99887766"
    asset = make_asset("60000.00", serial_number=secret, category="vehicle", name="Bike")
    api.put(f"/assets/{asset['id']}/vehicle", {"registration_number": "MH14ZZ5555"})
    api.put(f"/assets/{asset['id']}/vehicle", {"fuel_type": "petrol"})
    dump = json.dumps(
        [
            api.get("/assets").json(),
            api.get(f"/assets/{asset['id']}").json(),
            api.get(f"/assets/{asset['id']}/research-brief").json(),
        ]
    )
    audit_dump = json.dumps(list(AuditRecord.objects.values_list("before", "after")), default=str)
    for blob in (dump, audit_dump):
        assert (
            secret not in blob
            and "99887766" not in blob
            and "MH14ZZ5555" not in blob
            and "ZZ5555" not in blob
        )
    row = Asset.objects.get(id=asset["id"])
    assert secret.encode() not in bytes(row.serial_number_enc) and row.serial_last4 == "7766"


def test_unknown_fields_are_refused_on_every_write(api: Api, make_asset: Any) -> None:
    asset = make_asset()
    aid = asset["id"]
    for url, body in [
        (f"/assets/{aid}/valuations", {"password": "x"}),
        (f"/assets/{aid}/covers", {"pin": "1"}),
        (f"/assets/{aid}/claims", {"otp": "1"}),
        (f"/assets/{aid}/holders", {"cvv": "1"}),
        (f"/assets/{aid}/valuation-proposals", {"token": "1"}),
        (f"/assets/{aid}/expiries", {"x": 1}),
    ]:
        r = api.post(url, body)
        assert r.status_code == 422 and r.json()["code"] == "unknown_field", url
    assert api.post(f"/assets/{aid}/valuations", [1]).status_code == 422


def test_other_household_cannot_see_or_touch(
    api: Api, make_asset: Any, other_household: Any
) -> None:
    asset = make_asset()
    other = APIClient()
    other.force_authenticate(other_household["owner"])
    tenancy.activate_tenant(other_household["tenant"].id)
    assert other.get("/api/v1/assets").json()["items"] == []
    assert other.get(f"/api/v1/assets/{asset['id']}").status_code == 404
    assert (
        other.patch(f"/api/v1/assets/{asset['id']}", {"name": "x"}, format="json").status_code
        == 404
    )
    assert other.get(f"/api/v1/assets/{asset['id']}/covers").status_code == 404
    assert other.get("/api/v1/asset-values").json()["items"] == []
    assert other.get("/api/v1/purchase-candidates").json()["items"] == []
    assert APIClient().get("/api/v1/assets").status_code in (401, 403)


def test_member_sees_only_assets_they_hold_and_cannot_write(
    api: Api, make_asset: Any, member: Any, household: Any
) -> None:
    client, membership = member
    asset = make_asset("60000.00")
    assert client.get("/api/v1/assets").json()["items"] == []
    assert client.get(f"/api/v1/assets/{asset['id']}").status_code == 404
    api.post(
        f"/assets/{asset['id']}/holders",
        {"shares": [{"person_id": str(membership.person_id), "legal_pct": "100"}]},
    )
    assert [i["id"] for i in client.get("/api/v1/assets").json()["items"]] == [asset["id"]]
    assert client.get(f"/api/v1/assets/{asset['id']}").status_code == 200
    denied = client.post(
        "/api/v1/assets",
        {"category": "other", "name": "x", "capitalise_mode": "warranty_only"},
        format="json",
        HTTP_IDEMPOTENCY_KEY="member-1",
    )
    assert denied.status_code == 403 and denied.json()["code"] == "owner_only"
    assert (
        client.patch(f"/api/v1/assets/{asset['id']}", {"name": "x"}, format="json").status_code
        == 403
    )
    assert (
        client.patch("/api/v1/asset-settings", {"amc_lead_days": 3}, format="json").status_code
        == 403
    )
    assert client.get("/api/v1/asset-settings").status_code == 200


def test_cover_and_asset_are_document_link_targets(api: Api, make_asset: Any, actor: Any) -> None:
    from pfm.documents.application import targets

    asset = make_asset()
    cover = api.post(
        f"/assets/{asset['id']}/covers",
        {"kind": "amc", "provider": "V", "start_date": "2026-11-10"},
    ).json()
    claim = api.post(f"/assets/{asset['id']}/claims", {"issue": "Noise"}).json()
    for kind, ident, label in (
        ("asset", asset["id"], "Washing machine"),
        ("asset_cover", cover["id"], "Washing machine: V"),
        ("asset_claim", claim["id"], "Claim on Washing machine"),
    ):
        target = targets.get(kind)
        uid = uuid.UUID(ident)
        assert target.exists(uid) and not target.exists(uuid.uuid4())
        assert target.labels([uid]) == {uid: label}
        assert target.visible_to(actor, [uid]) == {uid}


def test_share_sums_are_enforced_by_the_database(make_asset: Any) -> None:
    asset = Asset.objects.get(id=make_asset()["id"])
    with pytest.raises(DatabaseError), transaction.atomic():
        version = AssetHoldingVersion.objects.create(
            asset=asset, effective_from=dt.date(2026, 11, 1)
        )
        AssetHoldingShare.objects.create(
            tenant_id=asset.tenant_id,
            version=version,
            person_id=uuid.uuid4(),
            legal_pct=60,
            responsibility_pct=100,
        )
        with connection.cursor() as cursor:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_append_only_tables_reject_change(make_asset: Any, api: Api) -> None:
    asset = Asset.objects.get(id=make_asset()["id"])
    api.post(
        f"/assets/{asset.id}/valuations",
        {"value": "1", "method": "owner_valuation", "source": "me", "value_date": "2026-11-20"},
    )
    link = AssetPurchaseLink.objects.filter(asset=asset).first()
    assert link is not None
    for model, obj in (
        (AssetPurchaseLink, link),
        (AssetValuation, AssetValuation.objects.filter(asset=asset).first()),
    ):
        with pytest.raises(DatabaseError), transaction.atomic():
            model.objects.filter(id=obj.id).update(
                amount=1
            ) if model is AssetPurchaseLink else model.objects.filter(id=obj.id).update(value=5)
        with pytest.raises(DatabaseError), transaction.atomic():
            model.objects.filter(id=obj.id).delete()
    _ = inr
