"""Turn parsed quotes into stored prices and bullion rates for held instruments."""

from __future__ import annotations

import datetime as dt
import logging
import urllib.parse
from collections.abc import Iterable
from decimal import Decimal

from django.db import transaction

from pfm.common.ids import uuid7
from pfm.investments.application import prices
from pfm.investments.infrastructure.models import BullionRate, Instrument
from pfm.investments.infrastructure.price_sources import (
    MetalQuote,
    Quote,
    amfi,
    bullion,
    exchange,
    fetch,
    json_prices,
    nps,
)

DEFAULT_QUARANTINE_PCT = Decimal(40)


def quotes_from_amfi_navs(navs: Iterable[amfi.Nav]) -> list[Quote]:
    return [Quote("amfi_code", n.scheme_code, n.on, n.nav, "INR", "amfi") for n in navs]


def quotes_from_amfi(text: str) -> list[Quote]:
    return quotes_from_amfi_navs(amfi.parse(text))


def load_quotes(
    quotes: Iterable[Quote],
    fetched_at: dt.datetime,
    quarantine_pct: Decimal = DEFAULT_QUARANTINE_PCT,
) -> int:
    """Store quotes whose instrument the platform knows (the store itself keeps held ones only)."""
    items = list(quotes)
    keys = {(q.identifier_type, q.identifier) for q in items}
    by_key = {
        (i.identifier_type, i.identifier): i.id
        for i in Instrument.objects.filter(identifier__in={k[1] for k in keys})
        if (i.identifier_type, i.identifier) in keys
    }
    rows = [
        prices.PriceRow(
            by_key[(q.identifier_type, q.identifier)], q.on, q.price, q.source, q.currency
        )
        for q in items
        if (q.identifier_type, q.identifier) in by_key
    ]
    return prices.store(rows, fetched_at, quarantine_pct)


@transaction.atomic
def load_bullion(quotes: Iterable[MetalQuote], fetched_at: dt.datetime) -> int:
    written = 0
    for q in quotes:
        current = BullionRate.objects.filter(
            metal=q.metal,
            purity=q.purity,
            rate_date=q.on,
            source=q.source,
            superseded_by__isnull=True,
        ).first()
        if current is not None and current.per_gram == q.per_gram:
            continue
        new = BullionRate(
            id=uuid7(),
            metal=q.metal,
            purity=q.purity,
            rate_date=q.on,
            per_gram=q.per_gram,
            source=q.source,
            fetched_at=fetched_at,
        )
        if current is not None:
            BullionRate.objects.filter(id=current.id).update(superseded_by_id=new.id)
        new.save(force_insert=True)
        written += 1
    return written


log = logging.getLogger(__name__)


def parse_sources(spec: str) -> dict[str, str]:
    """ "amfi=https://a/x,nps=https://b/y" as a dict; entries without a URL are ignored."""
    pairs = (item.split("=", 1) for item in spec.split(",") if "=" in item)
    return {k.strip(): v.strip() for k, v in pairs if v.strip()}


def refresh(
    sources: dict[str, str], fetched_at: dt.datetime, transport: fetch.Transport | None = None
) -> dict[str, int]:
    """Fetch and store each configured price file. One source failing is logged and skipped, so a
    missed day is tolerated and the other sources still load. Returns rows stored per source."""
    allowed = {urllib.parse.urlparse(u).hostname or "" for u in sources.values()}
    stored: dict[str, int] = {}
    for name, url in sources.items():
        try:
            text = fetch.get(url, allowed, transport)
            if name == "bullion":
                stored[name] = load_bullion(bullion.parse(text), fetched_at)
                continue
            if name == "amfi":
                quotes = quotes_from_amfi(text)
            elif name == "exchange":
                quotes = list(exchange.parse(text))
            elif name == "nps":
                quotes = list(nps.parse(text))
            elif name == "crypto":
                quotes = list(json_prices.parse_crypto(text))
            else:
                quotes = list(json_prices.parse_foreign(text))
            stored[name] = load_quotes(quotes, fetched_at)
        except (fetch.HostNotAllowed, ValueError, OSError) as exc:
            log.warning("price source %s skipped: %s", name, exc)
            stored[name] = 0
    return stored
