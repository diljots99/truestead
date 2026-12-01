"""Join the F01 and F02 OpenAPI contracts into one file for client generation (T005, T008).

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
EXTERNAL = "../../001-ledger-core/contracts/openapi.yaml#/"


def bundle() -> dict[str, Any]:
    first: dict[str, Any] = yaml.safe_load(F01.read_text(encoding="utf-8"))
    second: dict[str, Any] = yaml.safe_load(F02.read_text(encoding="utf-8").replace(EXTERNAL, "#/"))
    merged = dict(first)
    merged["paths"] = {**first["paths"], **second["paths"]}
    components = dict(first.get("components", {}))
    for kind, items in second.get("components", {}).items():
        # F02 re-declares F01's shared components as aliases; once merged they would point at
        # themselves, so only F02's own definitions are added.
        own = {
            name: item
            for name, item in items.items()
            if not (
                isinstance(item, dict) and str(item.get("$ref", "")).endswith(f"/{kind}/{name}")
            )
        }
        components[kind] = {**components.get(kind, {}), **own}
    merged["components"] = components
    merged["tags"] = [*first.get("tags", []), *second.get("tags", [])]
    return merged


def main() -> None:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "frontend" / ".openapi-bundle.yaml"
    target.write_text(
        yaml.safe_dump(bundle(), sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    print(f"Wrote {target}")


if __name__ == "__main__":
    main()
