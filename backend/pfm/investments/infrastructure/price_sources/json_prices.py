"""Crypto and foreign-stock prices from a JSON file.

Shape: {"date": "2026-11-27", "currency": "USD", "prices": {"AAPL": "190.12"}}. The owner may enter
these by hand instead (labelled owner estimate)."""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Iterator
from typing import Any

from . import Quote, positive


def parse(text: str, *, identifier_type: str, source: str) -> Iterator[Quote]:
    try:
        data: Any = json.loads(text)
        on = dt.date.fromisoformat(data["date"])
        currency = str(data.get("currency", "INR"))
        prices = dict(data["prices"])
    except (ValueError, KeyError, TypeError):
        return
    for symbol, raw in prices.items():
        price = positive(str(raw))
        if price is not None:
            yield Quote(identifier_type, str(symbol), on, price, currency, source)


def parse_crypto(text: str) -> Iterator[Quote]:
    return parse(text, identifier_type="ticker", source="crypto_exchange")


def parse_foreign(text: str) -> Iterator[Quote]:
    return parse(text, identifier_type="ticker", source="foreign_exchange")
