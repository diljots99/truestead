"""Problems the investments module raises (RFC 9457 codes, constitution VIII)."""

from __future__ import annotations

from pfm.common.problems import Conflict, NotVisible, Problem


class UnknownHolding(NotVisible):
    code = "unknown_holding"
    title = "No such holding"


class InvalidHolding(Problem):
    code = "invalid_holding"
    title = "The holding cannot be created"


class InvalidTransaction(Problem):
    code = "invalid_transaction"
    title = "The transaction cannot be recorded"


class SaleExceedsHolding(InvalidTransaction):
    code = "units_would_go_negative"
    title = "That would sell more than is held"


class ItemPledged(Conflict):
    code = "item_pledged"
    title = "The item is pledged to a loan"


class AlreadyReversed(Conflict):
    code = "already_reversed"
    title = "This transaction was already reversed"


class RateLimited(Problem):
    status = 429
    code = "rate_limited"
    title = "Too many reveals"


class NotAHolder(Problem):
    status = 403
    code = "not_a_holder"
    title = "Only the owner or a legal holder can see this"


class PeriodBlocked(Conflict):
    code = "period_locked"
    title = "A locked month blocks this change"
