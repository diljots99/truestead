"""Tests for the token generator: reference, layering and contrast checks, and the --check mode."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_tokens as bt  # noqa: E402


@pytest.fixture()
def tokens():
    return bt.build_tokens()


def errors_for(tokens):
    return bt.analyse(tokens)[0]


def test_committed_tokens_are_valid(tokens):
    assert errors_for(tokens) == []
    _, resolve = bt.analyse(tokens)[0], bt.analyse(tokens)[2]
    _report, fails, pairs = bt.contrast(resolve)
    assert fails == 0 and pairs > 0


def test_missing_alias_fails(tokens):
    tokens["semantic"]["color"]["bg"]["canvas"]["$value"] = "{primitive.color.nope.50}"
    assert any("bad alias in semantic.color.bg.canvas" in e for e in errors_for(tokens))


def test_semantic_raw_colour_fails(tokens):
    tokens["semantic"]["color"]["bg"]["canvas"]["$value"] = "#FF0000"
    errors = errors_for(tokens)
    assert any("semantic colour has raw value: semantic.color.bg.canvas" in e for e in errors)


def test_component_to_primitive_reference_fails(tokens):
    tokens["component"]["card"]["bg"]["$value"] = "{primitive.color.stone.0}"
    errors = errors_for(tokens)
    assert any("component token does not reference semantic: component.card.bg" in e for e in errors)


def test_token_without_type_fails(tokens):
    tokens["primitive"]["orphan"] = {"$value": 1}
    assert any("no $type: primitive.orphan" in e for e in errors_for(tokens))


def test_contrast_below_threshold_fails(tokens):
    # light grey text on the white surface is far below 4.5:1
    tokens["primitive"]["color"]["stone"]["600"]["$value"] = bt_color("#DDDDDD")
    resolve = bt.analyse(tokens)[2]
    _report, fails, _pairs = bt.contrast(resolve)
    assert fails > 0


def bt_color(hexs):
    h = hexs.lstrip("#")
    return {"colorSpace": "srgb", "components": [round(int(h[i : i + 2], 16) / 255, 4) for i in (0, 2, 4)], "hex": "#" + h.upper()}


def test_generate_is_deterministic():
    first, errors, fails = bt.generate()
    second, _, _ = bt.generate()
    assert errors == [] and fails == 0
    assert first == second
    assert os.path.join("design-system", "tokens", "theme.css") in first


def test_main_check_passes_on_committed_files():
    assert bt.main(["--check"]) == 0


def test_main_check_detects_drift_and_write_fixes_it(tmp_path):
    assert bt.main(["--check", "--repo", str(tmp_path)]) == 1  # nothing generated yet
    assert bt.main(["--repo", str(tmp_path)]) == 0  # writes the files
    assert bt.main(["--check", "--repo", str(tmp_path)]) == 0
    theme = tmp_path / "design-system" / "tokens" / "theme.css"
    theme.write_text(theme.read_text(encoding="utf-8") + "/* hand edit */", encoding="utf-8")
    assert bt.main(["--check", "--repo", str(tmp_path)]) == 1


def test_main_fails_on_invalid_tokens(monkeypatch, tmp_path):
    original = bt.build_tokens

    def broken():
        t = original()
        t["semantic"]["color"]["bg"]["canvas"]["$value"] = "{primitive.color.nope.1}"
        return t

    monkeypatch.setattr(bt, "build_tokens", broken)
    assert bt.main(["--repo", str(tmp_path)]) == 1
