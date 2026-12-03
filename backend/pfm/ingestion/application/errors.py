"""Problems shared by the ingestion application modules."""

from pfm.common.problems import Problem


class OwnerOnly(Problem):
    status = 403
    code = "owner_only"
    title = "Only the household owner can do this"
