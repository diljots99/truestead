"""Problems the dashboard raises (RFC 9457 codes, contract 403/404/409/422)."""

from __future__ import annotations

from pfm.common.problems import Problem as Problem


class ScopeNotAllowed(Problem):
    status = 403
    code = "not_visible"
    title = "You can see your own figures only"


class FutureAsOf(Problem):
    status = 422
    code = "future_as_of"
    title = "That date hasn't happened yet"


class RangeTooLong(Problem):
    status = 422
    code = "range_too_long"
    title = "That range is too long"


class RangeReversed(Problem):
    status = 422
    code = "range_reversed"
    title = "The range runs backwards"


class PeriodReversed(Problem):
    status = 422
    code = "period_reversed"
    title = "The period runs backwards"


class FuturePeriod(Problem):
    status = 422
    code = "future_period"
    title = "That period hasn't ended yet"


class UnknownLine(Problem):
    status = 404
    code = "not_found"
    title = "No such line"


class AlreadyShared(Problem):
    status = 409
    code = "already_shared"
    title = "Already shared with this person"


class NotAMember(Problem):
    status = 422
    code = "not_a_member"
    title = "That person doesn't have a sign-in"


class CannotShareWithSelf(Problem):
    status = 422
    code = "cannot_share_with_self"
    title = "You can't share with yourself"
