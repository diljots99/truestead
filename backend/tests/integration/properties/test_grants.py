from __future__ import annotations

import datetime as dt
import uuid

import pytest

from pfm.audit.application.services import AuditActor
from pfm.properties.application import grants
from pfm.properties.application.errors import Conflict, Invalid, NotFound
from pfm.properties.domain import access
from pfm.properties.infrastructure import models as m
from tests.integration.properties.conftest import TODAY

pytestmark = pytest.mark.django_db
WHO = uuid.UUID(int=5)
READ_PNL = [{"area": "pnl", "level": "read"}, {"area": "costs", "level": "write"}]


def make(actor: AuditActor, prop: m.ManagedProperty, **kw: object) -> m.PropertyGrant:
    args: dict[str, object] = {
        "principal_type": "guest", "principal_id": uuid.uuid4(), "role": "co_owner",
        "areas": READ_PNL, "granted_by": WHO,
    }  # fmt: skip
    args.update(kw)
    return grants.create_grant(actor, prop, **args)  # type: ignore[arg-type]


def test_lifecycle_and_domain_decision(actor: AuditActor, prop: m.ManagedProperty) -> None:
    g = make(actor, prop, expires_on=dt.date(2026, 12, 31))
    dom = grants.to_domain(g)
    res = access.Resource(prop.id, "pnl")
    assert not access.decide(dom, "read", res, TODAY)  # invited grants grant nothing
    active = grants.activate(actor, g)
    assert grants.get_grant(g.id).id == active.id and active.version == 2
    assert access.decide(grants.to_domain(active), "read", res, TODAY)
    assert not access.decide(grants.to_domain(active), "write", res, TODAY)
    with pytest.raises(Conflict):
        grants.activate(actor, g)
    revoked = grants.revoke(actor, g)
    assert not access.decide(grants.to_domain(revoked), "read", res, TODAY)
    with pytest.raises(Conflict):
        grants.revoke(actor, g)
    with pytest.raises(NotFound):
        grants.get_grant(uuid.uuid4())


def test_expiry_job(actor: AuditActor, prop: m.ManagedProperty) -> None:
    past = grants.activate(actor, make(actor, prop, expires_on=dt.date(2026, 11, 1)))
    make(actor, prop, expires_on=dt.date(2027, 1, 1))
    assert grants.expire_due(actor, TODAY) == 1
    assert grants.get_grant(past.id).status == "expired"
    assert grants.expire_due(actor, TODAY) == 0


def test_validation_and_manager_limits(actor: AuditActor, prop: m.ManagedProperty) -> None:
    for kw in (
        {"principal_type": "robot"},
        {"role": "owner"},
        {"areas": [{"area": "nope", "level": "read"}]},
        {"areas": [{"area": "pnl"}]},
        {"role": "tenant", "areas": [{"area": "bills", "level": "read"}]},
    ):
        with pytest.raises(Invalid):
            make(actor, prop, **kw)
    manager = grants.activate(
        actor,
        make(actor, prop, role="property_manager", areas=[{"area": "bills", "level": "read"}]),
    )
    tenancy_id = uuid.uuid4()
    ok = make(
        actor,
        prop,
        role="tenant",
        tenancy_id=tenancy_id,
        areas=[{"area": "bills", "level": "read"}],
        manager=manager,
    )
    assert ok.role == "tenant"
    with pytest.raises(Invalid):
        make(
            actor,
            prop,
            role="tenant",
            tenancy_id=tenancy_id,
            areas=[{"area": "bills", "level": "write"}],
            manager=manager,
        )


def test_pending_entries_post_nothing(actor: AuditActor, prop: m.ManagedProperty) -> None:
    e = grants.submit_pending(
        actor, prop, "costs", {"amount": "500", "note": "plumber"}, uuid.uuid4()
    )
    assert e.status == "pending" and e.status_fact == "Inferred"
    assert m.PendingEntry.objects.filter(status="pending").count() == 1
    with pytest.raises(Invalid):
        grants.submit_pending(actor, prop, "nope", {}, uuid.uuid4())
    grants.decide_pending(actor, e, True)
    assert e.status_fact == "Confirmed"
    with pytest.raises(Conflict):
        grants.decide_pending(actor, e, False)
    r = grants.submit_pending(actor, prop, "costs", {}, uuid.uuid4())
    grants.decide_pending(actor, r, False)
    assert r.status == "rejected" and r.status_fact == "Inferred"
