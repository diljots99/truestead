"""Multi-script normalisation and tokenisation for search (research R13). Pure Python.

English, Hindi (Devanagari), Punjabi (Gurmukhi), Urdu and Pashto (Arabic script) fold to one
comparable form: Unicode NFKC, case folding, zero-width characters removed, Arabic Yeh/Kaf/Heh
variants unified, diacritics and tatweel removed, digits of every script folded to ASCII, and the
Devanagari/Gurmukhi nukta dropped. Words break on anything that is not a letter, number or mark
(so the danda, punctuation and spaces all break). The folding tables are data, with a version.
"""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from pathlib import Path

_DATA = json.loads(
    (Path(__file__).parent / "reference" / "folding_v1.json").read_text(encoding="utf-8")
)
INDEX_VERSION: int = _DATA["index_version"]
_ZERO_WIDTH = {int(c, 16) for c in _DATA["zero_width"]}
_MAP = {int(k, 16): chr(int(v, 16)) for k, v in _DATA["map"].items()}
_DROP = {int(c, 16) for c in _DATA["drop"]}
_DIGIT_STARTS = [int(c, 16) for c in _DATA["digit_ranges"]]


@dataclass(frozen=True)
class Token:
    text: str  # the folded word
    start: int  # character offsets in the original text
    end: int
    position: int  # word number, 1-based


def _is_word_char(ch: str) -> bool:
    if ord(ch) in _ZERO_WIDTH:
        return True  # stays inside a word, removed when folding
    return unicodedata.category(ch)[0] in "LNM" or ord(ch) in _DROP


def fold(word: str) -> str:
    """Normalise one word to its comparable form."""
    out: list[str] = []
    for ch in unicodedata.normalize("NFKC", word).casefold():
        code = ord(ch)
        if code in _ZERO_WIDTH or code in _DROP:
            continue
        mapped = _MAP.get(code)
        if mapped is not None:
            out.append(mapped)
            continue
        for start in _DIGIT_STARTS:
            if start <= code <= start + 9:
                out.append(str(code - start))
                break
        else:
            out.append(ch)
    # Case folding can leave punctuation behind (a middle dot): keep word characters only.
    return unicodedata.normalize("NFC", "".join(c for c in out if _is_word_char(c)))


def tokenise(text: str) -> list[Token]:
    """Words of `text`, folded, with their offsets in the original text."""
    tokens: list[Token] = []
    start: int | None = None
    for i, ch in enumerate([*text, " "]):
        if _is_word_char(ch):
            if start is None:
                start = i
            continue
        if start is not None:
            word = fold(text[start:i])
            if word:
                tokens.append(Token(word, start, i, len(tokens) + 1))
            start = None
    return tokens
