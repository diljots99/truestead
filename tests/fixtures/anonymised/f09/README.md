# F09 fixtures (anonymised, synthetic)

Nothing here is real: no real statements, account numbers, names or amounts (CLAUDE.md). No binary
files are committed. `generate.py` builds every fixture in memory from a fixed seed, so two runs
give identical bytes. `backend/tests/conftest.py` exposes them as the `f09` fixture.

Run `python tests/fixtures/anonymised/f09/generate.py <output-dir>` to write them to disk.

| Fixture | What it is |
|---|---|
| `receipt_en.pdf` | Text-layer PDF receipt in English (known words: `chai`, `samosa`, `receipt`). |
| `receipt_{en,hi,pa,ur,ps}.png/.jpg` | Receipt images in English, Hindi, Punjabi, Urdu and Pashto: skew, noise and EXIF rotation (`*_photo.jpg`). |
| `scan_{lang}.pdf` | Image-only PDFs (no text layer) for each language, to force OCR. |
| `statement_*`, `letter_*`, `idcard_*` | Synthetic statements, letters and identity-style cards (fake numbers such as `ZZZZZ0000Z`). |
| `receipt.heic` | HEIC image. |
| `sheet.xlsx`, `sheet.xls`, `table.csv`, `note.txt`, `mail.eml`, `letter.docx` | One file of every other supported format. |
| `locked.pdf` | Password-protected PDF; the password is `test-password-only`. |
| `locked.xlsx` | Password-protected workbook, same test password. |
| `macro.xlsm` | A macro-enabled workbook (must be refused). |
| `eicar` | The standard antivirus test string (built at run time, never stored). |
| `oversize(n)` | A recipe: `n` bytes of PDF-shaped data for the size-limit tests. |
| `zip_bomb` | A small archive that expands past the safety limits. |

Fonts: the generator looks for the open Noto fonts (Devanagari, Gurmukhi, Naskh Arabic) in the
folder named by `F09_FONT_DIR`, then in the system fonts. Without a suitable font a script's image
fixtures are skipped, and the tests that need them skip with a clear reason.
