"""Default weights and bands, versioned constants (`defaults_v1`, data-model "Component keys")."""

from __future__ import annotations

from decimal import Decimal

from pfm.health.domain.types import ALL_KEYS, MAIN_KEYS, BandPoint, Key

DEFAULTS_VERSION = "defaults_v1"


def _points(*pairs: tuple[str, str]) -> tuple[BandPoint, ...]:
    return tuple(BandPoint(Decimal(t), Decimal(s)) for t, s in pairs)


DEFAULT_BANDS: dict[Key, tuple[BandPoint, ...]] = {
    Key.SAVINGS: _points(("0", "0"), ("0.10", "50"), ("0.20", "75"), ("0.30", "100")),
    Key.DEBT: _points(("0.20", "100"), ("0.30", "75"), ("0.40", "50"), ("0.60", "0")),
    Key.LIQUIDITY: _points(("0", "0"), ("1", "20"), ("3", "60"), ("6", "100")),
    Key.INVESTMENTS: _points(("0", "0"), ("0.10", "30"), ("0.25", "60"), ("0.50", "100")),
    Key.CREDIT_UTILISATION: _points(("0.10", "100"), ("0.30", "70"), ("0.50", "40"), ("0.90", "0")),
    Key.INSURANCE_COVER: _points(("0", "0"), ("0.50", "50"), ("1.00", "100")),
    Key.CREDIT_SCORE: _points(
        ("600", "0"), ("650", "40"), ("700", "60"), ("750", "80"), ("800", "100")
    ),
    Key.GOAL_PROGRESS: _points(("0", "0"), ("0.50", "50"), ("1.00", "100")),
}

DEFAULT_WEIGHTS: dict[Key, Decimal] = {
    k: (Decimal(25) if k in MAIN_KEYS else Decimal(0)) for k in ALL_KEYS
}

METRIC_UNIT: dict[Key, str] = {
    Key.SAVINGS: "ratio",
    Key.DEBT: "ratio",
    Key.LIQUIDITY: "months",
    Key.INVESTMENTS: "ratio",
    Key.CREDIT_UTILISATION: "ratio",
    Key.INSURANCE_COVER: "ratio",
    Key.CREDIT_SCORE: "points",
    Key.GOAL_PROGRESS: "ratio",
}

TITLES: dict[Key, str] = {
    Key.SAVINGS: "Savings rate",
    Key.DEBT: "Loan repayments against income",
    Key.LIQUIDITY: "Money you can reach quickly",
    Key.INVESTMENTS: "Share of assets invested",
    Key.CREDIT_UTILISATION: "Card limit used",
    Key.INSURANCE_COVER: "Insurance cover against targets",
    Key.CREDIT_SCORE: "Credit score",
    Key.GOAL_PROGRESS: "Goals on track",
}

GUIDANCE_LABEL = "Guidance computed from your recorded data. It is not financial advice."
