"""The over-earmark waterfall (research R3, OQ-7, OQ-10).

For each (account, member) the cover is that member's share of the balance. Earmarks on the same
cover are served from the highest-priority goal down, so the lowest-priority goals lose cover
first. Ties break by goal creation time, then goal id, then earmark id: the result is the same
whichever order the claims arrive in.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from pfm.goals.domain.types import ZERO


@dataclass(frozen=True)
class Claim:
    earmark_id: uuid.UUID
    goal_id: uuid.UUID
    account_id: uuid.UUID
    member_id: uuid.UUID
    amount: Decimal
    priority: int
    goal_created: dt.datetime


@dataclass(frozen=True)
class Counted:
    """What an earmark counts after the waterfall. Both are None when the cover is Unknown."""

    counted: Decimal | None
    shortfall: Decimal | None


Cover = Mapping[tuple[uuid.UUID, uuid.UUID], Decimal | None]


def allocate(claims: Sequence[Claim], cover: Cover) -> dict[uuid.UUID, Counted]:
    """Counted amount and shortfall per earmark. A missing or None cover means Unknown."""
    groups: dict[tuple[uuid.UUID, uuid.UUID], list[Claim]] = {}
    for claim in claims:
        groups.setdefault((claim.account_id, claim.member_id), []).append(claim)
    result: dict[uuid.UUID, Counted] = {}
    for key, group in groups.items():
        remaining = cover.get(key)
        ordered = sorted(
            group, key=lambda c: (c.priority, c.goal_created, str(c.goal_id), str(c.earmark_id))
        )
        for claim in ordered:
            if remaining is None:
                result[claim.earmark_id] = Counted(None, None)
                continue
            counted = min(claim.amount, max(remaining, ZERO))
            result[claim.earmark_id] = Counted(counted, claim.amount - counted)
            remaining -= counted
    return result


@dataclass(frozen=True)
class AccountPosition:
    """Free (unearmarked) balance and the over-earmark amount of one account."""

    free: Decimal
    over_earmarked: Decimal

    @property
    def is_over(self) -> bool:
        return self.over_earmarked > ZERO


def account_position(
    member_covers: Mapping[uuid.UUID, Decimal], claims: Sequence[Claim]
) -> AccountPosition:
    """Per member: free = max(cover - earmarked, 0); over = max(earmarked - cover, 0). Summed."""
    free = ZERO
    over = ZERO
    members = set(member_covers) | {c.member_id for c in claims}
    for member in members:
        cover = member_covers.get(member, ZERO)
        taken = sum((c.amount for c in claims if c.member_id == member), ZERO)
        free += max(cover - taken, ZERO)
        over += max(taken - cover, ZERO)
    return AccountPosition(free, over)
