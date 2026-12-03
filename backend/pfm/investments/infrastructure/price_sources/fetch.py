"""Fetching a published file. Only allow-listed hosts, no identifiers or cookies, a size cap."""

from __future__ import annotations

import urllib.parse
import urllib.request
from collections.abc import Callable

MAX_BYTES = 20_000_000
Transport = Callable[[str], bytes]


class HostNotAllowed(Exception):
    pass


def _urlopen(url: str) -> bytes:  # pragma: no cover - the live network call
    request = urllib.request.Request(url, headers={"User-Agent": "price-file-fetch"})  # noqa: S310
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
        data: bytes = response.read(MAX_BYTES + 1)
    return data


def get(url: str, allowed_hosts: set[str], transport: Transport | None = None) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in allowed_hosts or parsed.query:
        raise HostNotAllowed("Prices are only fetched from the configured HTTPS hosts.")
    data = (transport or _urlopen)(url)
    if len(data) > MAX_BYTES:
        raise ValueError("The price file is larger than expected.")
    return data.decode("utf-8", errors="replace")
