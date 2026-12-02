"""Deterministic synthetic fixtures for F09 (research R20). No real data, no binaries committed.

    python generate.py <output-dir>     write every fixture to a folder
    from generate import build_all      build them in memory: {name: bytes}
"""

from __future__ import annotations

import io
import os
import random
import sys
import zipfile
from pathlib import Path

SEED = 20260101
PASSWORD = "test-password-only"

# Known words per language: a receipt is rendered with these so search tests know what to find.
TEXTS: dict[str, list[str]] = {
    "en": ["Receipt", "Chai and samosa", "Total 120", "Thank you"],
    "hi": ["रसीद", "चाय और समोसा", "कुल 120", "धन्यवाद"],
    "pa": ["ਰਸੀਦ", "ਚਾਹ ਅਤੇ ਸਮੋਸਾ", "ਕੁੱਲ 120", "ਧੰਨਵਾਦ"],
    "ur": ["رسید", "چائے اور سموسہ", "کل 120", "شکریہ"],
    "ps": ["رسید", "چای او سموسه", "ټول 120", "مننه"],
}
_FONT_NAMES = {
    "en": ["arial.ttf", "NotoSans-Regular.ttf", "DejaVuSans.ttf"],
    "hi": ["NotoSansDevanagari-Regular.ttf", "Nirmala.ttc", "mangal.ttf"],
    "pa": ["NotoSansGurmukhi-Regular.ttf", "Nirmala.ttc", "raavi.ttf"],
    "ur": ["NotoNaskhArabic-Regular.ttf", "arial.ttf", "DejaVuSans.ttf"],
    "ps": ["NotoNaskhArabic-Regular.ttf", "arial.ttf", "DejaVuSans.ttf"],
}
_DIRS = [os.environ.get("F09_FONT_DIR", ""), "C:/Windows/Fonts", "/usr/share/fonts/truetype/noto",
         "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/noto"]


def _font(lang: str, size: int):  # type: ignore[no-untyped-def]
    from PIL import ImageFont

    for directory in filter(None, _DIRS):
        for name in _FONT_NAMES[lang]:
            path = Path(directory) / name
            if path.exists():
                return ImageFont.truetype(str(path), size)
    return None


def text_pdf(lines: list[str]) -> bytes:
    """A one-page PDF with a real text layer (ASCII only, Helvetica)."""
    stream = "BT /F1 14 Tf 50 750 Td 18 TL " + " ".join(
        f"({line.replace('(', '[').replace(')', ']')}) Tj T*" for line in lines
    ) + " ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def image(lang: str, *, photo: bool = False):  # type: ignore[no-untyped-def]
    """A receipt picture. `photo` adds skew, noise and an EXIF orientation. None if no font."""
    from PIL import Image, ImageDraw

    from PIL import features

    font = _font(lang, 34)
    if font is None or (lang != "en" and not features.check("raqm")):
        return None  # shaping Indic and Arabic-script text needs libraqm; skip rather than mis-draw
    rng = random.Random(SEED + sum(map(ord, lang)))
    img = Image.new("L", (900, 600), 255)
    draw = ImageDraw.Draw(img)
    for i, line in enumerate(TEXTS[lang]):
        if lang in ("ur", "ps"):
            draw.text((860, 40 + i * 80), line, font=font, fill=0, anchor="ra", direction="rtl")
        else:
            draw.text((40, 40 + i * 80), line, font=font, fill=0)
    if photo:
        img = img.rotate(2.5, expand=False, fillcolor=255)
        px = img.load()
        for _ in range(4000):
            x, y = rng.randrange(img.width), rng.randrange(img.height)
            px[x, y] = rng.randrange(120, 255)
    return img


def encode(img, fmt: str, **kw):  # type: ignore[no-untyped-def]
    buf = io.BytesIO()
    img.convert("RGB").save(buf, fmt, **kw)
    return buf.getvalue()


def _exif_rotated(img) -> bytes:  # type: ignore[no-untyped-def]
    from PIL import Image

    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90 clockwise to view
    return encode(img.rotate(90, expand=True), "JPEG", exif=exif.tobytes(), quality=85)


def locked_pdf() -> bytes:
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    for page in PdfReader(io.BytesIO(text_pdf(["Locked statement", "Test only"]))).pages:
        writer.add_page(page)
    writer.encrypt(PASSWORD, algorithm="AES-256")
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    return buf.getvalue()


def xlsx(rows: list[list[object]]) -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def xls(rows: list[list[object]]) -> bytes:
    import xlwt  # type: ignore[import-untyped]

    wb = xlwt.Workbook()
    ws = wb.add_sheet("Sheet1")
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            ws.write(r, c, value)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def docx(paragraphs: list[str]) -> bytes:
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    return _zip({
        "[Content_Types].xml": b'<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": b'<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": (
            '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
            + body + "</w:body></w:document>"
        ).encode(),
    })


def macro_xlsm() -> bytes:
    base = xlsx([["macro", 1]])
    with zipfile.ZipFile(io.BytesIO(base)) as z:
        files = {n: z.read(n) for n in z.namelist()}
    files["xl/vbaProject.bin"] = b"\xd0\xcf\x11\xe0 synthetic macro payload"
    files["[Content_Types].xml"] = files["[Content_Types].xml"].replace(
        b"spreadsheetml.sheet.main+xml", b"ms-excel.sheet.macroEnabled.main+xml"
    )
    return _zip(files)


def locked_xlsx() -> bytes:
    import msoffcrypto  # type: ignore[import-untyped]

    out = io.BytesIO()
    file = msoffcrypto.OfficeFile(io.BytesIO(xlsx([["Locked", 1]])))
    file.encrypt(PASSWORD, out)
    return out.getvalue()


def zip_bomb() -> bytes:
    return _zip({"big.txt": b"0" * (300 * 1024 * 1024 // 20)} | {f"f{i}.txt": b"0" * 1000 for i in range(5)})


def eicar() -> bytes:
    return (r"X5O!P%@AP[4\PZX54(P^)7CC)7}$" + "EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*").encode()


def oversize(n: int) -> bytes:
    return b"%PDF-1.7\n" + b"0" * (n - 9)


def build_all() -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    out["receipt_en.pdf"] = text_pdf(["Receipt", "Chai and samosa", "Total 120", "Thank you"])
    out["statement_en.pdf"] = text_pdf(["Synthetic Bank statement", "Account ZZZZ0000", "Closing 5000"])
    out["letter_en.pdf"] = text_pdf(["Dear Sir", "Policy renewal letter", "Policy POL-0001"])
    out["idcard_en.pdf"] = text_pdf(["Identity card", "Number ZZZZZ0000Z", "Name A. Synthetic"])
    out["locked.pdf"] = locked_pdf()
    rows = [["Date", "Item", "Amount"], ["2026-01-01", "Chai", 20], ["2026-01-02", "Samosa", 30]]
    out["sheet.xlsx"] = xlsx(rows)
    out["sheet.xls"] = xls(rows)
    out["locked.xlsx"] = locked_xlsx()
    out["macro.xlsm"] = macro_xlsm()
    out["table.csv"] = b"Date,Item,Amount\n2026-01-01,Chai,20\n2026-01-02,Samosa,30\n"
    out["note.txt"] = "Chai and samosa receipt note\n".encode()
    out["mail.eml"] = (
        b"From: a@example.test\r\nTo: b@example.test\r\nSubject: Receipt chai\r\n"
        b"Date: Thu, 01 Jan 2026 10:00:00 +0000\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n"
        b"Chai and samosa\r\n"
    )
    out["letter.docx"] = docx(["Policy renewal letter", "Chai and samosa"])
    out["zip_bomb.zip"] = zip_bomb()
    for lang in TEXTS:
        img = image(lang)
        if img is None:
            continue
        out[f"receipt_{lang}.png"] = encode(img, "PNG")
        out[f"receipt_{lang}.jpg"] = encode(img, "JPEG", quality=90)
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "PDF")
        out[f"scan_{lang}.pdf"] = buf.getvalue()
        photo = image(lang, photo=True)
        assert photo is not None
        out[f"receipt_{lang}_photo.jpg"] = _exif_rotated(photo)
        out[f"statement_{lang}.png"] = encode(img, "PNG")
        out[f"letter_{lang}.png"] = encode(img, "PNG")
        out[f"idcard_{lang}.png"] = encode(img, "PNG")
    base = image("en")
    if base is not None:
        try:
            import pillow_heif  # type: ignore[import-untyped]

            pillow_heif.register_heif_opener()
            out["receipt.heic"] = encode(base, "HEIF", quality=80)
        except Exception:  # noqa: BLE001 - the HEIC encoder is optional in some builds
            pass
    return out


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "f09-out")
    target.mkdir(parents=True, exist_ok=True)
    for name, data in build_all().items():
        (target / name).write_bytes(data)
    print(f"Wrote {len(build_all())} files to {target}")
