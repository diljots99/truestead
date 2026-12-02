"""Fail if an anonymised fixture looks like real financial data (CLAUDE.md, constitution X).

    python tests/fixtures/anonymised/check_no_real_data.py [paths...]

It is a tripwire, not a proof: it refuses long digit runs (account, card and phone numbers),
PAN-shaped identifiers, and e-mail addresses on real domains. Invented values are allowed through
`ALLOWED_DIGITS` (obvious sequences such as 123456789012) and the reserved `.test`, `.example`
and `.invalid` domains.
"""

from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent
ALLOWED_DIGITS = {
    "123456789012",
    "223456789012",
    "323456789012",
    "423456789012",
    "999999999999",
}
RESERVED = (".test", ".example", ".invalid", ".localhost")
LONG_DIGITS = re.compile(r"(?<![\d.])\d{9,}(?![\d])")
PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
EMAIL = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")
TEXT = {".py", ".json", ".md", ".txt", ".csv", ".yaml", ".yml", ".eml"}


def problems_in(text: str, name: str = "") -> list[str]:
    found = []
    for m in LONG_DIGITS.finditer(text):
        run = m.group(0)
        if run not in ALLOWED_DIGITS and len(set(run)) > 1 and not run.startswith("2026"):
            found.append(f"{name}: a digit run that could be an account or phone number")
    for m in PAN.finditer(text):
        if m.group(0) != "ZZZZZ0000Z":
            found.append(f"{name}: a PAN-shaped identifier ({m.group(0)[:2]}...)")
    for m in EMAIL.finditer(text):
        domain = m.group(1).lower()
        if not domain.endswith(RESERVED):
            found.append(f"{name}: an e-mail address on a real domain ({domain})")
    return found


def scan(paths: list[pathlib.Path]) -> list[str]:
    out: list[str] = []
    for base in paths:
        files = [base] if base.is_file() else sorted(base.rglob("*"))
        for path in files:
            if path.is_file() and path.suffix in TEXT and path.name != pathlib.Path(__file__).name:
                out += problems_in(
                    path.read_text(encoding="utf-8", errors="ignore"),
                    str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path),
                )
    return out


def main(argv: list[str]) -> int:
    paths = [pathlib.Path(p) for p in argv] or [ROOT]
    found = scan(paths)
    for line in found:
        print(line)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
