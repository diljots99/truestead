from django.urls import path

from pfm.cards.api import views as v

A = "cards/<uuid:account_id>"
urlpatterns = [
    path("cards", v.CardListView.as_view(), name="cards"),
    path(A, v.CardDetailView.as_view(), name="card"),
    path(f"{A}/limits", v.LimitsView.as_view(), name="card-limits"),
    path(f"{A}/cycle", v.CycleView.as_view(), name="card-cycle"),
    path(f"{A}/statements", v.StatementsView.as_view(), name="card-statements"),
    path(f"{A}/statements/<uuid:statement_id>", v.StatementDetailView.as_view()),
    path("card-dues", v.DuesView.as_view(), name="card-dues"),
    path(f"{A}/bills", v.BillsView.as_view(), name="card-bills"),
    path(f"{A}/bills/<uuid:statement_id>", v.BillDetailView.as_view()),
    path(f"{A}/outside-payments", v.OutsidePaymentsView.as_view()),
    path(f"{A}/emi-plans", v.PlansView.as_view(), name="card-emi-plans"),
    path(f"{A}/emi-plans/<uuid:plan_id>", v.PlanDetailView.as_view()),
    path(f"{A}/emi-plans/<uuid:plan_id>/pre-close", v.PlanPreCloseView.as_view()),
    path("emi-plans", v.AllPlansView.as_view(), name="emi-plans"),
    path("card-utilisation", v.UtilisationView.as_view(), name="card-utilisation"),
    path(f"{A}/utilisation-trend", v.TrendView.as_view()),
    path("card-costs", v.CostsView.as_view(), name="card-costs"),
    path(f"{A}/costs/lines", v.CostLinesView.as_view()),
    path(f"{A}/line-types/<uuid:entry_id>", v.LineTypeView.as_view()),
    path(f"{A}/rewards", v.RewardsView.as_view(), name="card-rewards"),
    path(f"{A}/add-ons", v.AddOnsView.as_view(), name="card-add-ons"),
    path(f"{A}/add-ons/<uuid:add_on_id>/close", v.AddOnCloseView.as_view()),
    path(f"{A}/disputes", v.DisputesView.as_view(), name="card-disputes"),
    path(f"{A}/disputes/<uuid:dispute_id>", v.DisputeDetailView.as_view()),
    path("card-settings", v.SettingsView.as_view(), name="card-settings"),
]
