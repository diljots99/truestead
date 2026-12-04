"""Per-household forecast settings with defaults, validation and audit (T017)."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from pfm.audit.application.services import AuditActor, record_audit
from pfm.forecast.application.errors import Invalid
from pfm.forecast.domain.model import Parameters
from pfm.forecast.infrastructure.models import ForecastSetting

FIELDS = (
    "spend_history_months",
    "outlier_multiple",
    "salary_window_days",
    "stale_days",
    "late_income_sensitivity_days",
    "alert_horizon_days",
    "realert_shortfall_growth",
    "disposable_income_view",
)
INT_RANGES = {
    "spend_history_months": (2, 12),
    "salary_window_days": (0, 7),
    "stale_days": (7, 120),
    "late_income_sensitivity_days": (1, 30),
    "alert_horizon_days": (1, 60),
}
VIEWS = ("actual_month", "monthly_equivalent")


def get() -> ForecastSetting:
    row = ForecastSetting.objects.first()
    if row is None:
        row = ForecastSetting()
        row.save()
    return row


def as_dict(row: ForecastSetting) -> dict[str, Any]:
    return {
        "spend_history_months": row.spend_history_months,
        "outlier_multiple": format(row.outlier_multiple, "f"),
        "salary_window_days": row.salary_window_days,
        "stale_days": row.stale_days,
        "late_income_sensitivity_days": row.late_income_sensitivity_days,
        "alert_horizon_days": row.alert_horizon_days,
        "realert_shortfall_growth": format(row.realert_shortfall_growth, "f"),
        "disposable_income_view": row.disposable_income_view,
    }


def parameters() -> Parameters:
    row = get()
    return Parameters(
        spend_history_months=row.spend_history_months,
        outlier_multiple=row.outlier_multiple,
        salary_window_days=row.salary_window_days,
        stale_days=row.stale_days,
        late_income_sensitivity_days=row.late_income_sensitivity_days,
    )


def _decimal(name: str, raw: Any) -> Decimal:
    try:
        return Decimal(str(raw))
    except InvalidOperation:
        raise Invalid(f"{name} must be a number.") from None


def update(data: dict[str, Any], audit: AuditActor) -> ForecastSetting:
    unknown = set(data) - set(FIELDS)
    if unknown:
        raise Invalid(f"Unknown setting: {', '.join(sorted(unknown))}.")
    row = get()
    before = as_dict(row)
    for name, (low, high) in INT_RANGES.items():
        if name in data:
            value = data[name]
            if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
                raise Invalid(f"{name} must be a whole number from {low} to {high}.")
            setattr(row, name, value)
    if "outlier_multiple" in data:
        value = _decimal("outlier_multiple", data["outlier_multiple"])
        if value <= 1:
            raise Invalid("outlier_multiple must be more than 1.")
        row.outlier_multiple = value
    if "realert_shortfall_growth" in data:
        value = _decimal("realert_shortfall_growth", data["realert_shortfall_growth"])
        if value <= 0:
            raise Invalid("realert_shortfall_growth must be more than 0.")
        row.realert_shortfall_growth = value
    if "disposable_income_view" in data:
        if data["disposable_income_view"] not in VIEWS:
            raise Invalid("disposable_income_view must be actual_month or monthly_equivalent.")
        row.disposable_income_view = data["disposable_income_view"]
    row.save()
    record_audit(
        audit, "forecast.settings.changed", "forecast_setting", row.id, before, as_dict(row)
    )
    return row
