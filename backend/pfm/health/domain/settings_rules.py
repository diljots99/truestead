"""Settings validation (FR-010, Q12): weights total exactly 100; bands are valid and monotonic."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal

from pfm.health.domain import bands
from pfm.health.domain.types import ALL_KEYS, MAIN_KEYS, BandPoint, Key

HUNDRED = Decimal(100)


class SettingsError(ValueError):
    """A settings change that is refused. `difference` is set for a weight total that is off."""

    def __init__(self, message: str, difference: Decimal | None = None) -> None:
        super().__init__(message)
        self.difference = difference


def validate_weights(weights: Mapping[Key, Decimal]) -> None:
    if set(weights) != set(ALL_KEYS):
        raise SettingsError("Give a weight for every component.")
    if any(w < 0 or w > HUNDRED for w in weights.values()):
        raise SettingsError("Each weight runs from 0 to 100.")
    total = sum(weights.values(), Decimal(0))
    if total != HUNDRED:
        diff = total - HUNDRED
        direction = "over" if diff > 0 else "under"
        raise SettingsError(
            f"The weights total {total.normalize():f}, which is {abs(diff).normalize():f} "
            f"{direction} 100.",
            diff,
        )
    if not any(weights[k] > 0 for k in MAIN_KEYS):
        raise SettingsError("At least one of the four main components needs a weight.")


def validate_bands(key: Key, points: Sequence[BandPoint]) -> None:
    try:
        bands.validate(key, points)
    except bands.BandError as exc:
        raise SettingsError(str(exc)) from exc
