from __future__ import annotations

from datetime import date
from uuid import UUID

import pytest

from pfm.properties.domain import access as ac

P, P2, T, T2, U = (UUID(int=i) for i in range(1, 6))
TODAY = date(2027, 1, 10)


def grant(role: str = "co_owner", **kw: object) -> ac.Grant:
    base: dict[str, object] = {
        "role": role,
        "property_id": P,
        "areas": (ac.AreaGrant("pnl", "read"), ac.AreaGrant("costs", "write")),
        "status": "active",
    }
    base.update(kw)
    return ac.Grant(**base)  # type: ignore[arg-type]


def res(area: str, **kw: object) -> ac.Resource:
    return ac.Resource(P, area, **kw)  # type: ignore[arg-type]


def test_levels_and_default_deny() -> None:
    g = grant()
    assert ac.decide(g, "read", res("pnl"), TODAY)
    assert not ac.decide(g, "write", res("pnl"), TODAY)
    assert ac.decide(g, "write", res("costs"), TODAY)
    assert ac.decide(g, "read", res("costs"), TODAY)
    assert not ac.decide(g, "read", res("rent"), TODAY)
    assert not ac.decide(None, "read", res("pnl"), TODAY)
    assert not ac.decide(g, "delete", res("pnl"), TODAY)
    assert not ac.decide(g, "read", res("secret"), TODAY)
    assert not ac.decide(g, "read", ac.Resource(P2, "pnl"), TODAY)


def test_status_and_expiry() -> None:
    for status in ("invited", "expired", "revoked"):
        assert not ac.decide(grant(status=status), "read", res("pnl"), TODAY)
    assert ac.decide(grant(expires_on=TODAY), "read", res("pnl"), TODAY)
    assert not ac.decide(grant(expires_on=date(2027, 1, 9)), "read", res("pnl"), TODAY)


def test_tenant_confined_to_own_tenancy() -> None:
    g = grant("tenant", areas=(ac.AreaGrant("bills", "read"),), tenancy_id=T)
    assert ac.decide(g, "read", res("bills", tenancy_id=T), TODAY)
    assert not ac.decide(g, "read", res("bills", tenancy_id=T2), TODAY)
    assert not ac.decide(g, "read", res("bills"), TODAY)
    no_tenancy = grant("tenant", areas=(ac.AreaGrant("bills", "read"),))
    assert not ac.decide(no_tenancy, "read", res("bills", tenancy_id=T), TODAY)


def test_scoped_non_tenant_grants() -> None:
    g = grant(tenancy_id=T, unit_id=U)
    assert ac.decide(g, "read", res("pnl"), TODAY)
    assert ac.decide(g, "read", res("pnl", tenancy_id=T, unit_id=U), TODAY)
    assert not ac.decide(g, "read", res("pnl", tenancy_id=T2), TODAY)
    assert not ac.decide(g, "read", res("pnl", unit_id=UUID(int=9)), TODAY)


def test_validate_areas() -> None:
    ok = ac.validate_areas("tenant", [ac.AreaGrant("bills", "read")])
    assert ok == (ac.AreaGrant("bills", "read"),)
    for role, areas in (
        ("owner", [ac.AreaGrant("pnl", "read")]),
        ("co_owner", [ac.AreaGrant("nope", "read")]),
        ("co_owner", [ac.AreaGrant("pnl", "admin")]),
        ("tenant", [ac.AreaGrant("pnl", "read")]),
        ("co_owner", [ac.AreaGrant("pnl", "read"), ac.AreaGrant("pnl", "write")]),
    ):
        with pytest.raises(ac.GrantError):
            ac.validate_areas(role, areas)


def test_manager_cannot_widen() -> None:
    m = grant(
        "property_manager", areas=(ac.AreaGrant("bills", "write"), ac.AreaGrant("rent", "read"))
    )
    assert ac.within_manager_grant(m, "tenant", [ac.AreaGrant("bills", "read")])
    assert ac.within_manager_grant(m, "tenant", [ac.AreaGrant("bills", "write")])
    assert not ac.within_manager_grant(m, "tenant", [ac.AreaGrant("rent", "write")])
    assert not ac.within_manager_grant(m, "tenant", [ac.AreaGrant("documents", "read")])
    assert not ac.within_manager_grant(m, "co_owner", [ac.AreaGrant("bills", "read")])
    assert not ac.within_manager_grant(grant(), "tenant", [ac.AreaGrant("bills", "read")])
