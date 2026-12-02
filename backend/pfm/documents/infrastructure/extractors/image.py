"""Photos and scans: apply EXIF orientation on an in-memory copy, grey, PNG for OCR."""

from __future__ import annotations

import io
from collections.abc import Iterator

import pillow_heif
from PIL import Image, ImageOps, UnidentifiedImageError

from pfm.documents.infrastructure.extractors.pages import Page, UnreadableDocument

pillow_heif.register_heif_opener()


def upright(data: bytes) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise UnreadableDocument("The image could not be opened.") from exc
    return ImageOps.exif_transpose(image).convert("L")


def png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def pages(data: bytes) -> Iterator[Page]:
    yield Page(1, "", png_bytes(upright(data)))
