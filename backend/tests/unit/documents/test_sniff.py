"""T028: content sniffing for every FR-001 format, macro and archive refusal, text encodings."""

from __future__ import annotations

import io
import zipfile
from typing import Any

import pytest

from pfm.documents.domain import sniff as sn


def test_every_fr001_format_is_recognised_by_content(f09: dict[str, bytes]) -> None:
    expected = {
        "receipt_en.pdf": sn.PDF,
        "receipt_en.jpg": sn.JPEG,
        "receipt_en.png": sn.PNG,
        "receipt.heic": sn.HEIC,
        "sheet.xls": sn.XLS,
        "sheet.xlsx": sn.XLSX,
        "letter.docx": sn.DOCX,
        "table.csv": sn.CSV,
        "mail.eml": sn.EML,
        "note.txt": sn.TXT,
        "locked.xlsx": sn.OFFICE_ENCRYPTED,
        "locked.pdf": sn.PDF,
    }
    for name, media_type in expected.items():
        assert sn.sniff(f09[name], name).media_type == media_type, name


def test_a_renamed_executable_is_refused(f09: dict[str, bytes]) -> None:
    result = sn.sniff(b"MZ\x90\x00\x03\x00\x00\x00", "invoice.pdf")
    assert result.media_type is None and result.refusal == "unsupported"


def test_macro_enabled_office_files_are_refused(f09: dict[str, bytes]) -> None:
    assert sn.sniff(f09["macro.xlsm"], "x.xlsx").refusal == "macro"


def test_a_zip_bomb_is_refused_by_ratio(f09: dict[str, bytes]) -> None:
    assert sn.sniff(f09["zip_bomb.zip"], "x.xlsx").refusal == "archive_limits"


def _zip(files: dict[str, bytes], level: int = zipfile.ZIP_STORED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", level) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def test_too_many_entries_is_refused() -> None:
    files = {f"f{i}": b"x" for i in range(sn.MAX_ZIP_ENTRIES + 1)}
    files["[Content_Types].xml"] = b"spreadsheetml"
    assert sn.sniff(_zip(files)).refusal == "archive_limits"


def test_total_size_limit_is_refused(monkeypatch: Any) -> None:
    monkeypatch.setattr(sn, "MAX_ZIP_UNCOMPRESSED", 10)
    assert sn.sniff(_zip({"[Content_Types].xml": b"spreadsheetml" * 3})).refusal == "archive_limits"


def test_other_zips_and_broken_zips_are_unsupported() -> None:
    assert sn.sniff(_zip({"a.txt": b"hi"})).refusal == "unsupported"  # no content types
    assert sn.sniff(_zip({"[Content_Types].xml": b"<Types/>"})).refusal == "unsupported"
    assert sn.sniff(b"PK\x03\x04 not a zip").refusal == "unsupported"


def test_ole_files_that_are_not_workbooks_are_unsupported() -> None:
    assert sn.sniff(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 100).refusal == "unsupported"


def test_csv_txt_and_eml_are_told_apart() -> None:
    assert sn.sniff(b"a,b\n1,2\n", "x.txt").media_type == sn.TXT  # the name breaks the tie
    assert sn.sniff(b"a,b\n1,2\n", "x.csv").media_type == sn.CSV
    assert sn.sniff(b"a;b\n1;2\n", "data").media_type == sn.CSV
    assert sn.sniff(b"just words here", "data").media_type == sn.TXT
    assert sn.sniff(b"From: a@b.test\r\nSubject: hi\r\n\r\nbody", "m.txt").media_type == sn.EML


@pytest.mark.parametrize(
    "data",
    [
        "tea, chai".encode("utf-8-sig"),
        "चाय, समोसा".encode("utf-16"),
        "café, crème".encode("cp1252"),
    ],
)
def test_text_encodings_are_accepted(data: bytes) -> None:
    assert sn.sniff(data, "x.csv").media_type == sn.CSV


def test_text_with_nul_bytes_or_empty_is_refused() -> None:
    assert sn.sniff(b"abc\x00def", "x.txt").media_type is None
    assert sn.sniff(b"   \n", "x.txt").media_type is None
    assert sn.sniff(b"\xff\xfe\x00", "x.txt").media_type is None  # bad UTF-16
    assert sn.decode_text(b"\x00") is None


def test_header_only_sniffing_is_for_binary_images_and_pdfs() -> None:
    assert sn.sniff_media_type(b"%PDF-1.7") == sn.PDF
    assert sn.sniff_media_type(b"plain text") is None


def test_macro_enabled_content_types_are_refused_even_without_a_macro_part() -> None:
    types = b'<Types><Override ContentType="vnd.ms-excel.sheet.macroEnabled.main+xml"/></Types>'
    assert sn.sniff(_zip({"[Content_Types].xml": types})).refusal == "macro"


def test_a_workbook_part_alone_identifies_an_xlsx() -> None:
    files = {"[Content_Types].xml": b"<Types/>", "xl/workbook.xml": b"<x/>"}
    assert sn.sniff(_zip(files)).media_type == sn.XLSX
