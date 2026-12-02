"""Text recognition behind a port (research R8): Tesseract over stdin and stdout.

The image goes in on standard input and the text comes out on standard output, so no plaintext
page image or text ever touches disk. There is no network access. A second engine can be added
behind the same `TextRecognizer` port if a language misses the accuracy gate.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

LANGUAGES = ("eng", "hin", "pan", "urd", "pus")
TIMEOUT_SECONDS = 90


class RecognitionFailed(Exception):
    pass


@dataclass(frozen=True)
class Recognised:
    text: str
    confidence: float | None
    engine: str


class TextRecognizer(Protocol):
    engine: str

    def recognise(self, image_png: bytes, languages: tuple[str, ...] = LANGUAGES) -> Recognised: ...


Runner = Callable[..., subprocess.CompletedProcess[bytes]]


class TesseractRecognizer:
    """Runs `tesseract stdin stdout`. `binary` and `runner` are injectable for tests."""

    def __init__(self, binary: str = "tesseract", runner: Runner | None = None) -> None:
        self.binary = binary
        self._run: Runner = runner or subprocess.run
        self.engine = "tesseract"

    def available(self) -> bool:
        return shutil.which(self.binary) is not None

    def _call(self, args: list[str], image: bytes) -> bytes:
        try:
            done = self._run(
                [self.binary, "stdin", "stdout", *args],
                input=image,
                capture_output=True,
                timeout=TIMEOUT_SECONDS,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RecognitionFailed("The text reader could not run.") from exc
        if done.returncode != 0:
            raise RecognitionFailed("The text reader could not read this page.")
        return bytes(done.stdout)

    def recognise(self, image_png: bytes, languages: tuple[str, ...] = LANGUAGES) -> Recognised:
        lang = "+".join(languages)
        text = self._call(["-l", lang, "--psm", "3"], image_png).decode("utf-8", "replace")
        tsv = self._call(["-l", lang, "--psm", "3", "tsv"], image_png).decode("utf-8", "replace")
        scores = []
        for row in tsv.splitlines()[1:]:
            cols = row.split("\t")
            if len(cols) == 12 and cols[0] == "5" and cols[11].strip():
                try:
                    scores.append(float(cols[10]))
                except ValueError:
                    continue
        confidence = round(sum(scores) / len(scores), 2) if scores else None
        return Recognised(text.strip(), confidence, self.engine)


_recognizer: TextRecognizer | None = None


def get_recognizer() -> TextRecognizer:
    global _recognizer
    if _recognizer is None:
        _recognizer = TesseractRecognizer()
    return _recognizer


def set_recognizer(recognizer: TextRecognizer | None) -> None:
    """Replace the recognizer (tests); None makes the next call build the default."""
    global _recognizer
    _recognizer = recognizer
