"""Problems the tax module raises (RFC 9457 codes from contracts/openapi.yaml)."""

from __future__ import annotations

from pfm.common.problems import Problem as Problem


class NoApprovedRuleSet(Problem):
    status = 409
    code = "no-approved-rule-set"
    title = "No approved tax rules for this year"


class ResidentialStatusNotSupported(Problem):
    status = 409
    code = "residential-status-not-supported"
    title = "This tax status is flagged for your chartered accountant"


class NotFound(Problem):
    status = 404
    code = "not_found"
    title = "Not found"


class Forbidden(Problem):
    status = 403
    code = "forbidden"
    title = "You cannot see this person's tax details"


class ChecksNotPassed(Problem):
    status = 409
    code = "checks-not-passed"
    title = "The checks have not passed for this exact content"


class NeedsConfirmation(Problem):
    status = 409
    code = "needs-confirmation"
    title = "Needs your confirmation first"


class TieOutFailed(Problem):
    status = 422
    code = "tie-out-failed"
    title = "The document's own totals do not add up"


class Invalid(Problem):
    status = 422
    code = "invalid"
    title = "That could not be saved"


class Conflict(Problem):
    status = 409
    code = "conflict"
    title = "That conflicts with what is already recorded"
