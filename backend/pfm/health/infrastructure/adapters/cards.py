"""Overall card utilisation from cards (006)."""

from __future__ import annotations

from decimal import Decimal

from pfm.cards.application import utilisation
from pfm.health.application import ports as p
from pfm.health.domain.types import Reason, Unknown
from pfm.health.infrastructure.adapters.debt import _actor


class CardsUtilisation:
    def overall(self, q: p.Query) -> p.CardUtilisation | Unknown:
        overall = utilisation.utilisation_json(_actor(q))["overall"]
        used, limit = Decimal(overall["used"]["amount"]), Decimal(overall["limit"]["amount"])
        if limit <= 0:
            return Unknown(Reason.PROVIDER_NOT_AVAILABLE)
        return p.CardUtilisation(used, limit)
