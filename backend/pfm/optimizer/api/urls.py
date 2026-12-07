from django.urls import path

from pfm.optimizer.api import views as v

urlpatterns = [
    path("optimizer/capacity", v.CapacityView.as_view(), name="optimizer-capacity"),
    path("optimizer/loan-costs", v.LoanCostsView.as_view(), name="optimizer-loan-costs"),
    path("optimizer/evaluations", v.EvaluationsView.as_view(), name="optimizer-evaluations"),
    path("optimizer/analyses", v.AnalysesView.as_view(), name="optimizer-analyses"),
    path(
        "optimizer/analyses/<str:analysis_id>",
        v.AnalysisDetailView.as_view(),
        name="optimizer-analysis",
    ),
    path(
        "optimizer/analyses/<str:analysis_id>/recomputation",
        v.AnalysisRecomputationView.as_view(),
        name="optimizer-analysis-recomputation",
    ),
    path(
        "optimizer/analyses/<str:analysis_id>/restoration",
        v.AnalysisRestorationView.as_view(),
        name="optimizer-analysis-restoration",
    ),
    path("optimizer/plans", v.PlansView.as_view(), name="optimizer-plans"),
    path("optimizer/plans/<str:plan_id>", v.PlanDetailView.as_view(), name="optimizer-plan"),
    path("optimizer/settings", v.SettingsView.as_view(), name="optimizer-settings"),
    path("optimizer/tax-inputs", v.TaxInputsView.as_view(), name="optimizer-tax-inputs"),
]
