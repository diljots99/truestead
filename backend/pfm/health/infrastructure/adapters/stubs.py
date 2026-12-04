"""Stand-ins for providers that do not exist yet (research R2): they answer Unknown, never zero.

- essential spending (005): categorisation has no "essential category" marking on main yet, so the
  port reports that nothing is marked and liquidity uses all expenses, saying so;
- insurance targets (018), credit score (020) and goals (014) are not built."""

from __future__ import annotations

from pfm.health.application import ports as p
from pfm.health.domain.types import Reason, Unknown

NOT_AVAILABLE = Unknown(Reason.PROVIDER_NOT_AVAILABLE)


class NoEssentialMarking:
    def average(self, q: p.Query, months: int = 6) -> p.EssentialSpend | None:
        return None


class NoInsurance:
    def cover(self, q: p.Query) -> p.InsuranceCover | Unknown:
        return NOT_AVAILABLE


class NoCreditScore:
    def latest(self, q: p.Query) -> p.CreditScoreReading | Unknown:
        return NOT_AVAILABLE


class NoGoals:
    def progress(self, q: p.Query) -> p.GoalsStatus | Unknown:
        return NOT_AVAILABLE
