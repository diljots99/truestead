"""Fail if a model declares a FloatField or a money package annotates with float (research R5)."""

from __future__ import annotations

import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent / "pfm"
MONEY_PACKAGES = ("ledger", "common", "ingestion", "optimizer")
# Page positions and OCR confidence are not money: geometry modules may use float (F03).
NOT_MONEY = {"readings.py", "layout.py", "layouts.py", "port.py", "fake.py", "rest.py", "imap.py"}


def problems_in(path: pathlib.Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "FloatField":
            found.append(f"{path}:{node.lineno}: FloatField is not allowed; use DecimalField")
        if isinstance(node, ast.Name) and node.id == "FloatField":
            found.append(f"{path}:{node.lineno}: FloatField is not allowed; use DecimalField")
        in_money = any(f"pfm{sep}{pkg}" in str(path) for pkg in MONEY_PACKAGES for sep in "/\\")
        in_money = in_money and path.name not in NOT_MONEY
        annotation = getattr(node, "annotation", None) if in_money else None
        if isinstance(annotation, ast.Name) and annotation.id == "float":
            found.append(f"{path}:{node.lineno}: float annotation in a money package")
    return found


def main(argv: list[str]) -> int:
    paths = [pathlib.Path(p) for p in argv] or sorted(ROOT.rglob("*.py"))
    found = [p for path in paths if "migrations" not in path.parts for p in problems_in(path)]
    for line in found:
        print(line)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
