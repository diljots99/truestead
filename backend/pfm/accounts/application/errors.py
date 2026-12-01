"""Problems the accounts module raises (RFC 9457 problem details with stable codes)."""

from __future__ import annotations

from pfm.common.problems import Problem


class OwnerOnly(Problem):
    status = 403
    code = "owner_only"
    title = "Only the household owner can do this"


class NotAHolder(Problem):
    status = 403
    code = "not_a_holder"
    title = "Only the owner or a legal holder can do this"


class RateLimited(Problem):
    status = 429
    code = "rate_limited"
    title = "Too many requests"


class InvalidShares(Problem):
    code = "invalid_shares"
    title = "The shares are not valid"
