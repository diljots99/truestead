from django.urls import path

from pfm.networth.api import views as v

urlpatterns = [
    path("dashboard", v.DashboardRoot.as_view()),
    path("dashboard/balance-sheet", v.BalanceSheetView.as_view()),
    path("dashboard/lines/<str:line_key>", v.LineItemsView.as_view()),
    path("dashboard/unknowns", v.UnknownsView.as_view()),
    path("dashboard/freshness", v.FreshnessView.as_view()),
    path("dashboard/liquidity", v.LiquidityView.as_view()),
    path("dashboard/cash-flow", v.CashFlowSeriesView.as_view()),
    path("dashboard/cash-flow/<str:month>", v.CashFlowMonthView.as_view()),
    path("dashboard/history", v.HistoryView.as_view()),
    path("dashboard/history/explanation", v.ExplanationView.as_view()),
    path("dashboard/forecast-tile", v.ForecastTileView.as_view()),
    path("dashboard/settings", v.SettingsView.as_view()),
    path("dashboard/shares", v.SharesView.as_view()),
    path("dashboard/shares/<uuid:share_id>/withdraw", v.ShareWithdrawView.as_view()),
    path("dashboard/shared-with-me", v.SharedWithMeView.as_view()),
]
