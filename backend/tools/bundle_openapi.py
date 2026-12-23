"""Join the F01, F02, F09, F03, F08 and F11 OpenAPI contracts into one file (T005, T008).

The bundle is the input for client generation.

F02's contract refers to F01's shared components (Money, Problem, ...) by relative file path. This
rewrites those to local references and merges the two documents, so `openapi-typescript` sees one
complete API. Where both define the same path (for example /people) F02's definition wins.

    uv run python tools/bundle_openapi.py ../frontend/.openapi-bundle.yaml
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
F01 = ROOT / "specs" / "001-ledger-core" / "contracts" / "openapi.yaml"
F02 = ROOT / "specs" / "002-account-management" / "contracts" / "openapi.yaml"
F09 = ROOT / "specs" / "003-document-vault" / "contracts" / "openapi.yaml"
F03 = ROOT / "specs" / "004-statement-ingestion" / "contracts" / "openapi.yaml"
F08 = ROOT / "specs" / "008-bills-obligations" / "contracts" / "openapi.yaml"
F11 = ROOT / "specs" / "012-cash-flow-forecast" / "contracts" / "openapi.yaml"
F23 = ROOT / "specs" / "023-payroll-slips" / "contracts" / "openapi.yaml"
EXTERNAL = "../../001-ledger-core/contracts/openapi.yaml#/"


def _merge(
    base: dict[str, Any], extra: dict[str, Any], *, base_wins: bool = False
) -> dict[str, Any]:
    """Add `extra`'s paths, components and tags to `base`.

    `extra` wins on a shared path or component, unless `base_wins` (F08 re-declares F01's Problem
    and Money shapes in its own file; the earlier definitions must stay).
    """
    merged = dict(base)
    merged["paths"] = (
        {**extra["paths"], **base["paths"]} if base_wins else {**base["paths"], **extra["paths"]}
    )
    components = dict(base.get("components", {}))
    for kind, items in extra.get("components", {}).items():
        # A later contract re-declares F01's shared components as aliases; once merged they would
        # point at themselves, so only its own definitions are added.
        own = {
            name: item
            for name, item in items.items()
            if not (
                isinstance(item, dict) and str(item.get("$ref", "")).endswith(f"/{kind}/{name}")
            )
        }
        existing = components.get(kind, {})
        components[kind] = {**own, **existing} if base_wins else {**existing, **own}
    merged["components"] = components
    merged["tags"] = [*base.get("tags", []), *extra.get("tags", [])]
    return merged


def bundle() -> dict[str, Any]:
    first: dict[str, Any] = yaml.safe_load(F01.read_text(encoding="utf-8"))
    second: dict[str, Any] = yaml.safe_load(F02.read_text(encoding="utf-8").replace(EXTERNAL, "#/"))
    third: dict[str, Any] = yaml.safe_load(F09.read_text(encoding="utf-8").replace(EXTERNAL, "#/"))
    fourth: dict[str, Any] = yaml.safe_load(F03.read_text(encoding="utf-8").replace(EXTERNAL, "#/"))
    fifth: dict[str, Any] = yaml.safe_load(F08.read_text(encoding="utf-8").replace(EXTERNAL, "#/"))
    sixth: dict[str, Any] = yaml.safe_load(F11.read_text(encoding="utf-8").replace(EXTERNAL, "#/"))
    merged = _merge(_merge(_merge(_merge(first, second), third), fourth), fifth, base_wins=True)
    merged = _merge(merged, sixth, base_wins=True)
    seventh: dict[str, Any] = yaml.safe_load(F23.read_text(encoding="utf-8"))
    return _merge(merged, seventh, base_wins=True)


def main() -> None:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "frontend" / ".openapi-bundle.yaml"
    target.write_text(
        yaml.safe_dump(bundle(), sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    print(f"Wrote {target}")


if __name__ == "__main__":
    main()
