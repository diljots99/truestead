"""Shared helpers: load the synthetic F03 generator and build layouts from it."""

from __future__ import annotations

import importlib.util
import pathlib
from typing import Any

_PATH = pathlib.Path(__file__).resolve().parents[4] / "tests/fixtures/anonymised/f03/generate.py"
_spec = importlib.util.spec_from_file_location("f03_generate", _PATH)
assert _spec is not None and _spec.loader is not None
gen: Any = importlib.util.module_from_spec(_spec)
import sys  # noqa: E402

sys.modules["f03_generate"] = gen
_spec.loader.exec_module(gen)


def layout_for(statement: Any, **kw: Any) -> Any:
    from pfm.ingestion.application.layouts import of_bytes

    return of_bytes("application/pdf", gen.render_pdf(statement, **kw))
