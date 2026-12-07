"""Safe prepayment capacity (research R4). Closed form: no search.

Prepaying `x` today lowers every later balance by exactly `x`, so the largest safe `x` is the
smallest headroom on the 90-day low path, and that day is the limiting date. A part that is not
known is never taken as zero: capacity is then 0 and the part is listed.
"""

from __future__ import annotations

from decimal import Decimal

from pfm.optimizer.domain.model import (
    ZERO,
    Breach,
    CapacityResult,
    InputSnapshot,
    q2,
)


def capacity(snapshot: InputSnapshot, cash_needed: Decimal | None = None) -> CapacityResult:
    """`cash_needed` is the principal to test plus its charge (Q2); None skips the breach check."""
    liq, emergency, dues, forecast = (
        snapshot.liquidity,
        snapshot.emergency,
        snapshot.dues,
        snapshot.forecast,
    )
    unknown: list[str] = []
    if liq.available_now is None or liq.accessible_with_notice is None:
        unknown.append("liquidity")
    if emergency.amount is None:
        unknown.append("emergency_target")
    if dues.amount is None:
        unknown.append("dues_30d")
    available = liq.available_now or ZERO
    notice = liq.accessible_with_notice or ZERO
    target = emergency.amount or ZERO
    due = dues.amount or ZERO
    tier = q2(available + notice - target - due)

    fc: Decimal | None = None
    limiting_date = None
    if forecast.status == "checked" and forecast.low_path:
        worst = min(forecast.low_path, key=lambda p: (p.balance - p.minimum, p.day))
        fc = q2(worst.balance - worst.minimum)
        limiting_date = worst.day
    forecast_reason = (
        None if fc is not None else (forecast.reason or "The forecast was not checked.")
    )

    if unknown:
        cap, shortfall, reason, limiting_date = ZERO, ZERO, "none", None
    else:
        bound = tier if fc is None else min(tier, fc)
        cap = max(ZERO, bound)
        shortfall = max(ZERO, -bound)
        if fc is not None and fc < tier:
            reason = "forecast"
        else:
            reason, limiting_date = "tier", None
    breach = None
    if cash_needed is not None and (cash_needed > cap or unknown):
        first = None
        if fc is not None:
            first = next(
                (p.day for p in forecast.low_path if p.balance - p.minimum - cash_needed < 0), None
            )
        breach = Breach(
            q2(max(ZERO, cash_needed - tier)),
            q2(max(ZERO, cash_needed - fc)) if fc is not None else ZERO,
            first,
        )
    return CapacityResult(
        available_now=q2(available),
        accessible_with_notice=q2(notice),
        notice_days=liq.notice_days,
        emergency_target=q2(target),
        emergency_target_method=emergency.method,
        emergency_target_confirm_needed=emergency.confirm_needed,
        dues_30d=q2(due),
        tier_capacity=tier,
        forecast_capacity=fc,
        forecast_reason=forecast_reason,
        capacity=q2(cap),
        limiting_date=limiting_date,
        limiting_reason=reason,
        shortfall=q2(shortfall),
        breach=breach,
        unknown_parts=tuple(unknown),
    )
