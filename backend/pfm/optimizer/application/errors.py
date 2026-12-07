from __future__ import annotations

from pfm.common.problems import Problem


class Invalid(Problem):
    code = "invalid_request"
    title = "That request can't be evaluated"


class NotFound(Problem):
    status = 404
    code = "not_found"
    title = "Not found"


class Superseded(Problem):
    status = 409
    code = "superseded_by_tax_planner"
    title = "The Tax planner owns these values"


class Closed(Problem):
    status = 409
    code = "plan_closed"
    title = "This plan is closed"
