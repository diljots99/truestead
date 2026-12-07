"""The access rules in one pure place (research R15). Every query and serializer asks this."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Literal

from pfm.insurance.domain.types import AREAS

Access = Literal["read", "read_write"]
MEMBER_AREAS = frozenset({"details", "premiums", "claims", "documents"})


@dataclass(frozen=True)
class PolicyParties:
    policy_id: str
    proposer_id: str | None
    payer_ids: tuple[str, ...]
    insured_ids: tuple[str, ...]


@dataclass(frozen=True)
class GrantFact:
    grantee_id: str
    policy_id: str
    area: str
    access: str
    expires_at: dt.datetime | None
    revoked: bool


@dataclass(frozen=True)
class Visibility:
    areas: dict[str, Access]  # area -> best access; empty means the policy is hidden

    @property
    def visible(self) -> bool:
        return bool(self.areas)

    def can(self, area: str, write: bool = False) -> bool:
        have = self.areas.get(area)
        return have == "read_write" if write else have is not None


HIDDEN = Visibility({})


def active_grant(grant: GrantFact, now: dt.datetime) -> bool:
    return not grant.revoked and (grant.expires_at is None or grant.expires_at > now)


def resolve(
    *,
    person_id: str,
    is_owner: bool,
    parties: PolicyParties,
    grants: list[GrantFact],
    now: dt.datetime,
    is_guest: bool = False,
) -> Visibility:
    if is_owner:
        return Visibility({a: "read_write" for a in AREAS})
    areas: dict[str, Access] = {}
    if not is_guest and (
        person_id == parties.proposer_id
        or person_id in parties.payer_ids
        or person_id in parties.insured_ids
    ):
        for area in MEMBER_AREAS:
            areas[area] = "read_write" if person_id == parties.proposer_id else "read"
        if person_id == parties.proposer_id:
            areas["nominees"] = "read_write"
    for grant in grants:
        if (
            grant.grantee_id != person_id
            or grant.policy_id != parties.policy_id
            or not active_grant(grant, now)
        ):
            continue
        if grant.area not in AREAS:
            continue
        if areas.get(grant.area) != "read_write":
            areas[grant.area] = (
                "read_write" if grant.access == "read_write" else areas.get(grant.area, "read")
            )
    return Visibility(areas)
