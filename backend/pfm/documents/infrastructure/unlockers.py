"""Check a file password in memory only: PDF through pdfium, Office files through msoffcrypto."""

from __future__ import annotations

import io

import msoffcrypto  # type: ignore[import-untyped]
import pypdfium2  # type: ignore[import-untyped]

from pfm.documents.domain import sniff as kinds


def is_user_password_protected(media_type: str, data: bytes) -> bool:
    """Does the file need a password to open? (An owner-password-only PDF does not.)"""
    if media_type == kinds.PDF:
        try:
            pypdfium2.PdfDocument(data).close()
        except pypdfium2.PdfiumError as exc:
            return "password" in str(exc).lower()
        return False
    return media_type == kinds.OFFICE_ENCRYPTED


def check_password(media_type: str, data: bytes, password: str) -> bool:
    """True if `password` opens the file. Nothing is kept."""
    if media_type == kinds.PDF:
        try:
            pypdfium2.PdfDocument(data, password=password).close()
        except pypdfium2.PdfiumError:
            return False
        return True
    if media_type == kinds.OFFICE_ENCRYPTED:
        try:
            office = msoffcrypto.OfficeFile(io.BytesIO(data))
            office.load_key(password=password)
            office.decrypt(io.BytesIO())
        except Exception:
            return False
        return True
    return False


def decrypt_office(data: bytes, password: str) -> bytes:
    """The readable bytes of an encrypted Office file, in memory."""
    office = msoffcrypto.OfficeFile(io.BytesIO(data))
    office.load_key(password=password)
    out = io.BytesIO()
    office.decrypt(out)
    return out.getvalue()
