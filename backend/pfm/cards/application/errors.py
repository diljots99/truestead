"""Problems the cards module raises (stable codes, plain words)."""

from __future__ import annotations

from decimal import Decimal

from pfm.common.problems import Problem


class IdentityFailed(Problem):
    code = "summary_identity_failed"
    title = "The statement summary does not add up"

    def __init__(self, computed_total: Decimal, difference: Decimal) -> None:
        super().__init__(
            f"The printed figures add up to {computed_total}, which is {difference} away from "
            "the printed total due. Nothing was recorded; check the statement.",
            computed_total=str(computed_total),
            difference=str(difference),
        )
        self.computed_total = computed_total
        self.difference = difference


class OwnerOnly(Problem):
    status = 403
    code = "owner_only"
    title = "Only the household owner can do this"
