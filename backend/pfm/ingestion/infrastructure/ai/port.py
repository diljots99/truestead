"""The AI reader port (optional, off by default; FR-035). The owner's own key, redacted input."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Completion:
    text: str
    input_tokens: int
    output_tokens: int


class AiError(Exception):
    pass


class AiReader(Protocol):
    def complete(self, system: str, user: str, model: str) -> Completion: ...
