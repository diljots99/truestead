"""The price store: immutable, superseding rows; lookups by "latest on or before" (R6, R7).

Fetching is done by the adapters in `infrastructure/price_sources`; this module only writes what
they return and reads it back. Corrections add a row and point the old one at it, so a valuation
as of a past knowledge date is reproducible.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction
from django.db.models import Q

from pfm.common.ids import uuid7
from pfm.investments.domain.valuation import PricePoint, is_weekday
from pfm.investments.infrastructure.models import (
    BullionRate,
    BusinessCalendar,
    Holding,
    Instrument,
    PublishedPrice,
)


@dataclass(frozen=True)
class PriceRow:
    instrument_id: uuid.UUID
    price_date: dt.date
    price: Decimal
    source: str
    currency: str = "INR"
    payload_ref: str = ""
    price_timestamp: dt.datetime | None = None


def points_for(
    instrument_id: uuid.UUID | None, as_of: dt.date, knowledge: dt.datetime | None = None
) -> list[PricePoint]:
    """The newest usable price on or before `as_of` (one per source). `knowledge` reproduces what
    was known at an earlier moment: rows fetched later, and corrections made later, are ignored."""
    if instrument_id is None:
        return []
    qs = PublishedPrice.objects.filter(
        instrument_id=instrument_id, price_date__lte=as_of, quarantined=False
    )
    if knowledge is None:
        qs = qs.filter(superseded_by__isnull=True)
    else:
        qs = qs.filter(fetched_at__lte=knowledge).filter(
            Q(superseded_by__isnull=True) | Q(superseded_by__fetched_at__gt=knowledge)
        )
    newest: dict[str, PublishedPrice] = {}
    for row in qs.order_by("-price_date", "-fetched_at"):
        newest.setdefault(row.source, row)
    return [PricePoint(r.price_date, r.price, r.source) for r in newest.values()]


def bullion_rates(metal: str, as_of: dt.date) -> tuple[dict[str, Decimal], dt.date | None]:
    """Latest rate per purity on or before the date, and the date of the newest one."""
    rows = BullionRate.objects.filter(
        metal=metal, rate_date__lte=as_of, quarantined=False, superseded_by__isnull=True
    ).order_by("-rate_date")
    rates: dict[str, Decimal] = {}
    newest: dt.date | None = None
    for row in rows:
        if row.purity not in rates:
            rates[row.purity] = row.per_gram
            newest = newest or row.rate_date
    return rates, newest


def is_working_day_fn(start: dt.date, end: dt.date) -> Callable[[dt.date], bool]:
    """A working-day test for a date range from the stored calendar; weekends otherwise."""
    listed = {
        r.day: r.is_working_day
        for r in BusinessCalendar.objects.filter(day__gte=start, day__lte=end)
    }

    def check(day: dt.date) -> bool:
        return listed.get(day, is_weekday(day))

    return check


def calendar_last_updated() -> dt.datetime | None:
    row = BusinessCalendar.objects.order_by("-loaded_at").first()
    return row.loaded_at if row else None


@transaction.atomic
def store(rows: Iterable[PriceRow], fetched_at: dt.datetime, quarantine_pct: Decimal) -> int:
    """Write prices for held instruments only. A move above the threshold since the previous price
    is stored quarantined and excluded until reviewed. A changed price for a stored day supersedes
    the old row. Returns how many rows were written."""
    held = set(
        Holding.objects.filter(instrument_id__isnull=False).values_list("instrument_id", flat=True)
    )
    written = 0
    for item in rows:
        if item.instrument_id not in held:
            continue
        current = PublishedPrice.objects.filter(
            instrument_id=item.instrument_id,
            price_date=item.price_date,
            source=item.source,
            superseded_by__isnull=True,
        ).first()
        if current is not None and current.price == item.price:
            continue
        previous = (
            PublishedPrice.objects.filter(
                instrument_id=item.instrument_id,
                price_date__lt=item.price_date,
                quarantined=False,
                superseded_by__isnull=True,
            )
            .order_by("-price_date")
            .first()
        )
        moved = (
            previous is not None
            and previous.price > 0
            and abs(item.price - previous.price) / previous.price * 100 > quarantine_pct
        )
        new = PublishedPrice(
            id=uuid7(),
            instrument_id=item.instrument_id,
            price_date=item.price_date,
            price=item.price,
            currency=item.currency,
            source=item.source,
            price_timestamp=item.price_timestamp,
            source_payload_ref=item.payload_ref,
            fetched_at=fetched_at,
            quarantined=moved,
        )
        if current is not None:  # foreign keys are deferred, so the old row may point ahead
            PublishedPrice.objects.filter(id=current.id).update(superseded_by_id=new.id)
        new.save(force_insert=True)
        written += 1
    return written


def held_instruments() -> Sequence[Instrument]:
    ids = Holding.objects.filter(instrument_id__isnull=False, state="active").values_list(
        "instrument_id", flat=True
    )
    return list(Instrument.objects.filter(id__in=set(ids)))
