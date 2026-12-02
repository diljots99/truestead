"""DOCX: the text of word/document.xml, parsed with defusedxml (no entity expansion)."""

from __future__ import annotations

import io
import zipfile
from collections.abc import Iterator

from defusedxml import ElementTree  # type: ignore[import-untyped]

from pfm.documents.infrastructure.extractors.pages import Page, UnreadableDocument

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def pages(data: bytes) -> Iterator[Page]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            root = ElementTree.fromstring(z.read("word/document.xml"))
    except Exception as exc:
        raise UnreadableDocument("The document could not be opened.") from exc
    paragraphs = ["".join(t.text or "" for t in p.iter(f"{W}t")) for p in root.iter(f"{W}p")]
    yield Page(1, "\n".join(p for p in paragraphs if p))
