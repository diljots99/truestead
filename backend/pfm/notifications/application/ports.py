"""Ports of the notifications module: channel providers and item resolvers (research R9).

Providers are adapters registered by the composition root (apps.py); tests register fakes.
Other features register an item resolver per `ref_type` so dispatch can re-check live status at
send time without notifications importing any business module.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from pfm.notifications.domain.provider import ChannelProvider, SendContext, SendResult
from pfm.notifications.domain.templates import ItemFacts


@dataclass(frozen=True)
class ResolvedItem:
    """The live state of one alert item at send time."""

    live: bool = True
    cancel_reason: str | None = None
    facts: ItemFacts = field(default_factory=ItemFacts)


Resolver = Callable[[uuid.UUID], ResolvedItem]

_providers: dict[str, ChannelProvider] = {}
_resolvers: dict[str, Resolver] = {}


def register_provider(channel: str, provider: ChannelProvider) -> None:
    _providers[channel] = provider


def provider_for(channel: str) -> ChannelProvider | None:
    return _providers.get(channel)


def register_resolver(ref_type: str, resolver: Resolver) -> None:
    _resolvers[ref_type] = resolver


def resolve(ref_type: str, ref_id: uuid.UUID) -> ResolvedItem:
    resolver = _resolvers.get(ref_type)
    return resolver(ref_id) if resolver else ResolvedItem()


__all__ = [
    "ChannelProvider",
    "ItemFacts",
    "ResolvedItem",
    "Resolver",
    "SendContext",
    "SendResult",
    "provider_for",
    "register_provider",
    "register_resolver",
    "resolve",
]
