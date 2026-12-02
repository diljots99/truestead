"""T024 (unit part): the Tesseract adapter and the benchmark helpers, with a fake subprocess."""

from __future__ import annotations

import subprocess
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from pfm.documents.infrastructure import recognizer as rc
from pfm.documents.infrastructure.management.commands import documents_ocr_benchmark as bench

TSV = (
    "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
    "5\t1\t1\t1\t1\t1\t0\t0\t1\t1\t90\tchai\n"
    "5\t1\t1\t1\t1\t2\t0\t0\t1\t1\t70\tsamosa\n"
    "4\t1\t1\t1\t1\t0\t0\t0\t1\t1\t-1\t\n"
    "5\t1\t1\t1\t1\t3\t0\t0\t1\t1\tbad\tx\n"
)


def fake_run(stdout_text: str = "chai samosa\n", code: int = 0) -> Any:
    calls: list[list[str]] = []

    def run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        calls.append(cmd)
        assert kwargs["input"] == b"IMG" and kwargs["timeout"] == rc.TIMEOUT_SECONDS
        out = TSV if cmd[-1] == "tsv" else stdout_text
        return subprocess.CompletedProcess(cmd, code, out.encode(), b"")

    run.calls = calls  # type: ignore[attr-defined]
    return run


def test_recognise_reads_stdin_and_stdout_and_averages_confidence() -> None:
    run = fake_run()
    result = rc.TesseractRecognizer(runner=run).recognise(b"IMG", ("eng", "hin"))
    assert (
        result.text == "chai samosa" and result.confidence == 80.0 and result.engine == "tesseract"
    )
    assert run.calls[0][:4] == ["tesseract", "stdin", "stdout", "-l"]
    assert run.calls[0][4] == "eng+hin"


def test_no_confident_words_means_no_confidence() -> None:
    def run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(cmd, 0, b"header\n" if cmd[-1] == "tsv" else b"x", b"")

    assert rc.TesseractRecognizer(runner=run).recognise(b"IMG").confidence is None


def test_a_failing_or_unrunnable_reader_raises() -> None:
    with pytest.raises(rc.RecognitionFailed):
        rc.TesseractRecognizer(runner=fake_run(code=1)).recognise(b"IMG")

    def boom(*a: Any, **k: Any) -> Any:
        raise subprocess.TimeoutExpired("t", 1)

    with pytest.raises(rc.RecognitionFailed):
        rc.TesseractRecognizer(runner=boom).recognise(b"IMG")


def test_availability_and_factory() -> None:
    assert rc.TesseractRecognizer(binary="definitely-not-installed-xyz").available() is False
    rc.set_recognizer(None)
    assert isinstance(rc.get_recognizer(), rc.TesseractRecognizer)
    sentinel: Any = object()
    rc.set_recognizer(sentinel)
    assert rc.get_recognizer() is sentinel
    rc.set_recognizer(None)


def test_accuracy_helpers() -> None:
    assert bench.word_accuracy(["a b", "c"], "a c d") == pytest.approx(66.666, abs=0.01)
    assert bench.word_accuracy([], "x") == 0.0
    assert bench.top5_retrieval(["a"], "a") == 100.0


def test_benchmark_refuses_without_tesseract(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rc.TesseractRecognizer, "available", lambda self: False)
    with pytest.raises(CommandError, match="not installed"):
        call_command("documents_ocr_benchmark")


def test_benchmark_reports_languages_and_fails_under_the_gate(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(rc.TesseractRecognizer, "available", lambda self: True)
    monkeypatch.setattr(
        rc.TesseractRecognizer,
        "recognise",
        lambda self, image, languages=rc.LANGUAGES: rc.Recognised("Receipt", None, "tesseract"),
    )
    with pytest.raises(CommandError, match="Under the gate"):
        call_command("documents_ocr_benchmark")
    assert "en: word accuracy" in capsys.readouterr().out
