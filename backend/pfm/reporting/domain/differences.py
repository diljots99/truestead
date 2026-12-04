"""The difference engine for saved reports (US7, research R7.3-R7.4).

Compares a saved result with a regenerated one: which lines changed, and which entries were added,
removed or moved between lines (from the entry ids kept per line key).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class LineChange:
    key: str
    label: str
    column: int
    before: str | None
    after: str | None
    added_entries: list[str] = field(default_factory=list)
    removed_entries: list[str] = field(default_factory=list)


@dataclass
class Differences:
    changed: list[LineChange]
    added_lines: list[str]
    removed_lines: list[str]

    @property
    def identical(self) -> bool:
        return not (self.changed or self.added_lines or self.removed_lines)

    def to_json(self) -> dict[str, Any]:
        return {
            "identical": self.identical,
            "changed": [vars(c) for c in self.changed],
            "added_lines": self.added_lines,
            "removed_lines": self.removed_lines,
        }


def _lines(result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for statement in result.get("statements", [result]):
        for section in statement.get("sections", []):
            for line in section["lines"]:
                out[f"{statement['kind']}/{line['key']}"] = line
    return out


def diff(
    saved: dict[str, Any],
    fresh: dict[str, Any],
    saved_index: dict[str, list[str]],
    fresh_index: dict[str, list[str]],
) -> Differences:
    old, new = _lines(saved), _lines(fresh)
    changed: list[LineChange] = []
    for key in sorted(old.keys() & new.keys()):
        for column, (a, b) in enumerate(zip(old[key]["values"], new[key]["values"], strict=False)):
            if a != b:
                short = key.split("/", 1)[1]
                before_ids, after_ids = (
                    set(saved_index.get(key, saved_index.get(short, []))),
                    set(fresh_index.get(key, fresh_index.get(short, []))),
                )
                changed.append(
                    LineChange(
                        key,
                        new[key]["label"],
                        column,
                        a,
                        b,
                        sorted(after_ids - before_ids),
                        sorted(before_ids - after_ids),
                    )
                )
    return Differences(changed, sorted(new.keys() - old.keys()), sorted(old.keys() - new.keys()))
