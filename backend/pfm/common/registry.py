"""Registry of net-worth contributors and sources (F07 research R2).

Each module registers itself from its own `AppConfig.ready()`; the dashboard asks the registry and
never imports a source. A source that is not registered simply is not there: its record kinds are
listed as "not yet tracked", never as zero.
"""

from __future__ import annotations

from typing import Any

from pfm.common.networth_contract import NetWorthContributor


class RegistryError(ValueError):
    pass


_contributors: dict[str, NetWorthContributor] = {}
_sources: dict[str, Any] = {}

SOURCE_NAMES = (
    "share_resolver",
    "obligations",
    "payroll",
    "investment_flows",
    "forecast",
)


def register_contributor(contributor: NetWorthContributor) -> None:
    if contributor.module in _contributors:
        raise RegistryError(f"{contributor.module} is already registered.")
    _contributors[contributor.module] = contributor


def contributors() -> list[NetWorthContributor]:
    return [_contributors[k] for k in sorted(_contributors)]


def register_source(name: str, source: Any) -> None:
    if name not in SOURCE_NAMES:
        raise RegistryError(f"Unknown source {name!r}.")
    if name in _sources:
        raise RegistryError(f"{name} is already registered.")
    _sources[name] = source


def source(name: str) -> Any | None:
    """The registered source, or None when no module provides it yet."""
    return _sources.get(name)


def clear() -> None:
    """Forget everything (tests only)."""
    _contributors.clear()
    _sources.clear()
