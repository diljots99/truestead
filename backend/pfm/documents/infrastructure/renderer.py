"""Server-side page rendering to WebP (research R9). Nothing is cached or persisted.

PDF pages come from pdfium; images are decoded with Pillow (HEIC through pillow-heif) with EXIF
orientation applied to the rendering only. The stored original is never touched.
"""

from __future__ import annotations

import io

from PIL import Image

from pfm.documents.domain import sniff as kinds
from pfm.documents.infrastructure.extractors import pdf as pdf_reader
from pfm.documents.infrastructure.extractors.pages import UnreadableDocument

MIN_WIDTH, MAX_WIDTH, DEFAULT_WIDTH = 200, 2400, 1000
VIEWABLE = (kinds.PDF, kinds.JPEG, kinds.PNG, kinds.HEIC)


class PageOutOfRange(Exception):
    pass


def clamp_width(width: int | None) -> int:
    return max(MIN_WIDTH, min(MAX_WIDTH, width or DEFAULT_WIDTH))


def _webp(image: Image.Image, width: int) -> bytes:
    image = image.convert("RGB")
    if image.width != width:
        height = max(1, round(image.height * width / image.width))
        image = image.resize((width, height), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, "WEBP", quality=80)
    return buffer.getvalue()


def render_page(
    media_type: str, data: bytes, page: int, width: int, password: str | None = None
) -> bytes:
    if media_type == kinds.PDF:
        pdf = pdf_reader.open_pdf(data, password)
        try:
            if not 1 <= page <= len(pdf):
                raise PageOutOfRange
            pdf_page = pdf[page - 1]
            try:
                scale = width / pdf_page.get_width()
                return _webp(pdf_page.render(scale=scale).to_pil(), width)
            finally:
                pdf_page.close()
        finally:
            pdf.close()
    if media_type in kinds.IMAGE_TYPES:
        if page != 1:
            raise PageOutOfRange
        try:
            img = Image.open(io.BytesIO(data))
            img.load()
        except OSError as exc:
            raise UnreadableDocument("The image could not be opened.") from exc
        from PIL import ImageOps

        return _webp(ImageOps.exif_transpose(img), width)
    raise UnreadableDocument("This kind of file can't be shown here.")
