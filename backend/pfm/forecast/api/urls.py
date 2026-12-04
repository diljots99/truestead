from django.urls import path

from pfm.forecast.api import views as v

urlpatterns = [
    path("forecast", v.OverviewView.as_view(), name="forecast"),
    path("forecast/runs", v.RunsView.as_view(), name="forecast-runs"),
    path("forecast/runs/<str:run_id>", v.RunDetailView.as_view(), name="forecast-run"),
    path("forecast/assumptions", v.AssumptionsView.as_view(), name="forecast-assumptions"),
    path("forecast/balances", v.BalancesView.as_view(), name="forecast-balances"),
    path("forecast/items", v.ItemsView.as_view(), name="forecast-items"),
    path("forecast/flags", v.FlagsView.as_view(), name="forecast-flags"),
    path("forecast/flags/<str:flag_id>", v.FlagDetailView.as_view(), name="forecast-flag"),
    path("forecast/disposable-income", v.DisposableView.as_view(), name="forecast-disposable"),
    path("forecast/year-end-savings", v.YearEndView.as_view(), name="forecast-year-end"),
    path("forecast/six-month-position", v.PositionView.as_view(), name="forecast-position"),
    path("forecast/income-status", v.IncomeStatusView.as_view(), name="forecast-income"),
    path("forecast/income-proposals", v.ProposalsView.as_view(), name="forecast-proposals"),
    path(
        "forecast/income-proposals/<str:proposal_id>/confirm",
        v.ProposalConfirmView.as_view(),
        name="forecast-proposal-confirm",
    ),
    path(
        "forecast/income-proposals/<str:proposal_id>/dismiss",
        v.ProposalDismissView.as_view(),
        name="forecast-proposal-dismiss",
    ),
    path("forecast/spending-estimates", v.SpendingView.as_view(), name="forecast-spending"),
    path(
        "forecast/outliers/<str:entry_id>/decision",
        v.OutlierDecisionView.as_view(),
        name="forecast-outlier",
    ),
    path("forecast/account-minimums", v.MinimumsView.as_view(), name="forecast-minimums"),
    path(
        "forecast/account-minimums/<str:account_id>",
        v.MinimumDetailView.as_view(),
        name="forecast-minimum",
    ),
    path("forecast/planned-items", v.PlannedItemsView.as_view(), name="forecast-planned"),
    path(
        "forecast/planned-items/<str:item_id>",
        v.PlannedItemDetailView.as_view(),
        name="forecast-planned-item",
    ),
    path("forecast/scenarios", v.ScenariosView.as_view(), name="forecast-scenarios"),
    path(
        "forecast/scenarios/<str:scenario_id>",
        v.ScenarioDetailView.as_view(),
        name="forecast-scenario",
    ),
    path(
        "forecast/scenarios/<str:scenario_id>/planned-items",
        v.ScenarioPlannedView.as_view(),
        name="forecast-scenario-planned",
    ),
    path(
        "forecast/scenarios/<str:scenario_id>/overrides",
        v.ScenarioOverridesView.as_view(),
        name="forecast-scenario-overrides",
    ),
    path(
        "forecast/scenarios/<str:scenario_id>/overrides/<str:override_id>",
        v.ScenarioOverrideDetailView.as_view(),
        name="forecast-scenario-override",
    ),
    path(
        "forecast/scenarios/<str:scenario_id>/comparison",
        v.ScenarioComparisonView.as_view(),
        name="forecast-scenario-comparison",
    ),
    path("forecast/accuracy", v.AccuracyView.as_view(), name="forecast-accuracy"),
    path(
        "forecast/accuracy/records",
        v.AccuracyRecordsView.as_view(),
        name="forecast-accuracy-records",
    ),
    path("forecast/settings", v.SettingsView.as_view(), name="forecast-settings"),
]
