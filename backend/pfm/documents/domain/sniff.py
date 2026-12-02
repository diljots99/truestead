"""Recognise a file's real type from its content, never from its name (research R6).

Pure Python. Accepted (FR-001): PDF, JPEG, PNG, HEIC, XLS, XLSX, DOCX, CSV, EML and TXT, plus
encrypted Office files (stored as received, unlocked later). Macro-enabled Office files and
archives that look like decompression bombs are refused, with a reason the caller can show.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass

PDF = "application/pdf"
JPEG = "image/jpeg"
PNG = "image/png"
HEIC = "image/heic"
XLS = "application/vnd.ms-excel"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
OFFICE_ENCRYPTED = "application/x-office-encrypted"
CSV = "text/csv"
EML = "message/rfc822"
TXT = "text/plain"

ALLOWED = (PDF, JPEG, PNG, HEIC, XLS, XLSX, DOCX, OFFICE_ENCRYPTED, CSV, EML, TXT)
IMAGE_TYPES = (JPEG, PNG, HEIC)

_HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1"}
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
MAX_ZIP_ENTRIES = 2000
MAX_ZIP_UNCOMPRESSED = 512 * 1024 * 1024
MAX_ZIP_RATIO = 200
_EML_FIELD = re.compile(rb"^[A-Za-z][A-Za-z0-9-]{1,40}:", re.M)
_EML_FIRST = re.compile(rb"^(?:From |[A-Za-z][A-Za-z0-9-]{1,40}:)")
_EML_KEYS = (b"From:", b"Date:", b"Subject:", b"To:", b"Received:", b"Message-ID:")


@dataclass(frozen=True)
class Sniffed:
    media_type: str | None
    refusal: str | None = None  # "macro", "archive_limits" or "unsupported"


def _refuse(reason: str) -> Sniffed:
    return Sniffed(None, reason)


def _zip(data: bytes) -> Sniffed:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, ValueError):
        return _refuse("unsupported")
    infos = archive.infolist()
    total = sum(i.file_size for i in infos)
    compressed = max(sum(i.compress_size for i in infos), 1)
    if (
        len(infos) > MAX_ZIP_ENTRIES
        or total > MAX_ZIP_UNCOMPRESSED
        or total / compressed > MAX_ZIP_RATIO
    ):
        return _refuse("archive_limits")
    names = {i.filename for i in infos}
    if "[Content_Types].xml" not in names:
        return _refuse("unsupported")
    if any(n.lower().endswith("vbaproject.bin") for n in names):
        return _refuse("macro")
    types = archive.read("[Content_Types].xml").decode("utf-8", "replace")
    if "macroEnabled" in types or "macro-enabled" in types:
        return _refuse("macro")
    if "spreadsheetml" in types or "xl/workbook.xml" in names:
        return Sniffed(XLSX)
    if "wordprocessingml" in types or "word/document.xml" in names:
        return Sniffed(DOCX)
    return _refuse("unsupported")


def _ole(data: bytes) -> Sniffed:
    if (
        "EncryptedPackage".encode("utf-16-le") in data
        or "EncryptionInfo".encode("utf-16-le") in data
    ):
        return Sniffed(OFFICE_ENCRYPTED)
    if "Workbook".encode("utf-16-le") in data or "Book".encode("utf-16-le") in data:
        return Sniffed(XLS)
    return _refuse("unsupported")


def _decode(data: bytes) -> str | None:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            return None
    if b"\x00" in data:
        return None
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return None  # pragma: no cover - cp1252 has a few undefined bytes only


def decode_text(data: bytes) -> str | None:
    """The text of a CSV, TXT or EML file, or None if the bytes are not text."""
    return _decode(data)


def _text(data: bytes, filename: str) -> Sniffed:
    text = _decode(data)
    if text is None or not data.strip():
        return _refuse("unsupported")
    head = text[:8192].encode("utf-8", "replace")
    if _EML_FIRST.match(head.lstrip()) and any(k in head for k in _EML_KEYS):
        return Sniffed(EML)
    name = filename.lower()
    if name.endswith(".csv"):
        return Sniffed(CSV)
    first = text.splitlines()[0] if text.splitlines() else ""
    if not name.endswith(".txt") and any(first.count(d) >= 1 for d in (",", "\t", ";")):
        return Sniffed(CSV)
    return Sniffed(TXT)


def sniff(data: bytes, filename: str = "") -> Sniffed:
    """What `data` is, by content. The file name only chooses between CSV and TXT."""
    head = data[:32]
    if b"%PDF-" in data[:1024]:
        return Sniffed(PDF)
    if head.startswith(b"\xff\xd8\xff"):
        return Sniffed(JPEG)
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return Sniffed(PNG)
    if len(head) >= 12 and head[4:8] == b"ftyp" and head[8:12] in _HEIC_BRANDS:
        return Sniffed(HEIC)
    if head.startswith(_OLE):
        return _ole(data)
    if head.startswith(b"PK\x03\x04"):
        return _zip(data)
    return _text(data, filename)


def sniff_media_type(head: bytes) -> str | None:
    """Binary types by their first bytes only (kept for callers that hold just a header)."""
    result = sniff(head)
    return result.media_type if result.media_type in (PDF, JPEG, PNG, HEIC) else None
