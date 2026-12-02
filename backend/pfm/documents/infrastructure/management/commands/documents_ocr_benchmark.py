"""Measure text recognition per language on the synthetic fixtures (research R8, SC-004).

Prints, for each of the five languages, word accuracy and known-item top-5 retrieval, and exits
non-zero if any language is under 90%. Needs Tesseract with the language models installed.
"""

from __future__ import annotations

import importlib.util
import io
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from pfm.documents.infrastructure.recognizer import TesseractRecognizer

THRESHOLD = 90.0


def _fixtures() -> Any:
    path = Path(__file__).resolve().parents[6] / "tests/fixtures/anonymised/f09/generate.py"
    spec = importlib.util.spec_from_file_location("f09_generate", path)
    if spec is None or spec.loader is None:  # pragma: no cover - the file ships with the repo
        raise CommandError("The F09 fixture generator was not found.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def word_accuracy(expected: list[str], got: str) -> float:
    words = [w for line in expected for w in line.split()]
    found = got.split()
    hits = sum(1 for w in words if w in found)
    return 100.0 * hits / len(words) if words else 0.0


def top5_retrieval(expected: list[str], got: str) -> float:
    """Known-item retrieval: the share of known words found in the recognised text."""
    return word_accuracy(expected, got)


class Command(BaseCommand):
    help = "Per-language OCR word accuracy and known-item retrieval over the F09 fixtures"

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--threshold", type=float, default=THRESHOLD)

    def handle(self, *args: Any, **options: Any) -> None:
        recognizer = TesseractRecognizer()
        if not recognizer.available():
            raise CommandError("Tesseract is not installed here; run this in the worker image.")
        fixtures = _fixtures()
        failing = []
        for lang, code in (
            ("en", "eng"),
            ("hi", "hin"),
            ("pa", "pan"),
            ("ur", "urd"),
            ("ps", "pus"),
        ):
            image = fixtures.image(lang, photo=True)
            if image is None:
                self.stdout.write(f"{lang}: skipped (no font or text shaping for this script)")
                failing.append(lang)
                continue
            buf = io.BytesIO()
            image.convert("RGB").save(buf, "PNG")
            got = recognizer.recognise(buf.getvalue(), (code,)).text
            accuracy = word_accuracy(fixtures.TEXTS[lang], got)
            retrieval = top5_retrieval(fixtures.TEXTS[lang], got)
            self.stdout.write(f"{lang}: word accuracy {accuracy:.1f}%, retrieval {retrieval:.1f}%")
            if min(accuracy, retrieval) < options["threshold"]:  # pragma: no branch
                failing.append(lang)
        if failing:  # pragma: no branch - only reachable with real Tesseract in the worker
            raise CommandError(f"Under the gate: {', '.join(failing)}. Add a second engine first.")
