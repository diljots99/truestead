"""Recognise a file's real type from its first bytes, never from its name (research R12).

Pure Python. Allowed for F01: PDF, JPEG, PNG and HEIC.
"""

from __future__ import annotations

ALLOWED = ("application/pdf", "image/jpeg", "image/png", "image/heic")
_HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1"}


def sniff_media_type(head: bytes) -> str | None:
    """The media type if `head` (the file's first bytes) is an allowed type, else None."""
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(head) >= 12 and head[4:8] == b"ftyp" and head[8:12] in _HEIC_BRANDS:
        return "image/heic"
    return None
