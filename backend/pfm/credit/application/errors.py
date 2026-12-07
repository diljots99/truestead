"""Problems the credit module raises (RFC 9457 codes from contracts/openapi.yaml)."""

from __future__ import annotations

from pfm.common.problems import Problem as Problem


class NotFound(Problem):
    status = 404
    code = "not_found"
    title = "Not found"


class Forbidden(Problem):
    status = 403
    code = "forbidden"
    title = "You cannot do this"


class Invalid(Problem):
    status = 422
    code = "invalid"
    title = "That could not be saved"


class Conflict(Problem):
    status = 409
    code = "conflict"
    title = "That conflicts with what is already recorded"


class NotAvailable(Problem):
    status = 409
    code = "not_available"
    title = "Not available"
