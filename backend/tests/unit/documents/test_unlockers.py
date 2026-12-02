"""T090: lock detection and password checks, in memory."""

from __future__ import annotations

import io

from pfm.documents.domain import sniff as kinds
from pfm.documents.infrastructure import unlockers

PASSWORD = "test-password-only"


def test_a_user_password_pdf_is_locked_and_an_open_one_is_not(f09: dict[str, bytes]) -> None:
    assert unlockers.is_user_password_protected(kinds.PDF, f09["locked.pdf"]) is True
    assert unlockers.is_user_password_protected(kinds.PDF, f09["receipt_en.pdf"]) is False
    assert unlockers.is_user_password_protected(kinds.PDF, b"%PDF-1.7 not a pdf") is False


def test_an_owner_password_only_pdf_is_not_locked() -> None:
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    writer.encrypt("", owner_password="owner-only", algorithm="AES-256")
    buf = io.BytesIO()
    writer.write(buf)
    assert PdfReader(io.BytesIO(buf.getvalue())).is_encrypted
    assert unlockers.is_user_password_protected(kinds.PDF, buf.getvalue()) is False


def test_encrypted_office_files_are_detected(f09: dict[str, bytes]) -> None:
    assert unlockers.is_user_password_protected(kinds.OFFICE_ENCRYPTED, f09["locked.xlsx"])
    assert not unlockers.is_user_password_protected(kinds.XLSX, f09["sheet.xlsx"])


def test_wrong_and_right_passwords(f09: dict[str, bytes]) -> None:
    assert unlockers.check_password(kinds.PDF, f09["locked.pdf"], PASSWORD) is True
    assert unlockers.check_password(kinds.PDF, f09["locked.pdf"], "nope") is False
    assert unlockers.check_password(kinds.OFFICE_ENCRYPTED, f09["locked.xlsx"], PASSWORD) is True
    assert unlockers.check_password(kinds.OFFICE_ENCRYPTED, f09["locked.xlsx"], "nope") is False
    assert unlockers.check_password(kinds.TXT, b"plain", PASSWORD) is False
    plain = unlockers.decrypt_office(f09["locked.xlsx"], PASSWORD)
    assert kinds.sniff(plain).media_type == kinds.XLSX
