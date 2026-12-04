"""Smallest covering transfer and the latest safe date (R8). Guidance only: nothing moves."""

from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Sequence
from decimal import Decimal

from pfm.forecast.domain import calendar
from pfm.forecast.domain.flags import threshold_on
from pfm.forecast.domain.format import money_text
from pfm.forecast.domain.model import ZERO, AccountState, Flag, Suggestion


def suggest(
    flags: Sequence[Flag],
    accounts: Sequence[AccountState],
    low_lines: dict[str, dict[dt.date, Decimal]],
    as_of: dt.date,
    days: Sequence[dt.date],
) -> list[Flag]:
    """Attach a suggestion to each flag, in date order, on a working copy of the low lines."""
    work = {a: dict(series) for a, series in low_lines.items()}
    by_id = {a.id: a for a in accounts}
    out: list[Flag] = []
    for flag in sorted(flags, key=lambda f: (f.first_breach_date, f.account_id)):
        recipient = by_id[flag.account_id]
        by_date = max(
            as_of + dt.timedelta(days=1), calendar.minus_working_days(flag.first_breach_date, 1)
        )
        span = [d for d in days if d >= by_date]
        best: tuple[Decimal, AccountState] | None = None
        for donor in accounts:
            if (
                donor.id == flag.account_id
                or donor.currency != recipient.currency
                or donor.id not in work
            ):
                continue
            headroom = min((work[donor.id][d] - threshold_on(donor, d) for d in span), default=ZERO)
            if best is None or headroom > best[0]:
                best = (headroom, donor)
        if best is not None and best[0] >= flag.shortfall > 0:
            donor = best[1]
            for d in span:
                work[donor.id][d] -= flag.shortfall
                work[recipient.id][d] += flag.shortfall
            text = (
                f"Guidance: moving {money_text(flag.shortfall, recipient.currency)} from {donor.name} "  # noqa: E501
                f"to {recipient.name} by {by_date:%d %b %Y} would cover this "
                "(assuming no bank holiday). Nothing is moved for you."
            )
            suggestion = Suggestion(True, flag.shortfall, donor.id, by_date, text, best[0])
        else:
            room = max(best[0], ZERO) if best else ZERO
            who = (
                f" The most spare cash is {money_text(room, recipient.currency)} in {best[1].name}."
                if best and room > 0
                else ""
            )
            text = f"Guidance: no single account can cover this.{who} Nothing is moved for you."
            suggestion = Suggestion(False, flag.shortfall, None, by_date, text, room)
        out.append(dataclasses.replace(flag, suggestion=suggestion))
    return out
