"""Problems the health module raises (RFC 9457 codes)."""

from __future__ import annotations

from pfm.common.problems import Problem as Problem


class WeightsDoNotTotal(Problem):
    status = 422
    code = "weights_do_not_total_100"
    title = "The weights must total 100"


class InvalidSettings(Problem):
    status = 422
    code = "invalid_settings"
    title = "Those settings are not valid"


class VersionMismatch(Problem):
    status = 412
    code = "version_mismatch"
    title = "The settings changed since you opened them"


class NotFound(Problem):
    status = 404
    code = "not_found"
    title = "Not found"


class BadScope(Problem):
    status = 422
    code = "invalid_scope"
    title = "The scope is not valid"
