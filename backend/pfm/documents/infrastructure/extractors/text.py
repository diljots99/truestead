"""CSV and TXT: decoded as the sniffer decodes them."""

from __future__ import annotations

from collections.abc import Iterator

from pfm.documents.domain.sniff import decode_text
from pfm.documents.infrastructure.extractors.pages import Page, UnreadableDocument


def pages(data: bytes) -> Iterator[Page]:
    text = decode_text(data)
    if text is None:
        raise UnreadableDocument("The text could not be decoded.")
    yield Page(1, text.strip())
