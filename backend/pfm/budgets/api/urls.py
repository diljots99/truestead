from django.urls import path

from pfm.budgets.api import views as v

urlpatterns = [
    path("budgets", v.BudgetListView.as_view()),
    path("budgets/overview", v.OverviewView.as_view()),
    path("budgets/proposals", v.ProposalsView.as_view()),
    path("budgets/bulk", v.BulkView.as_view()),
    path("budgets/rollover", v.RolloverView.as_view()),
    path("budgets/period-summary", v.PeriodSummaryView.as_view()),
    path("budgets/period-summary/acknowledge", v.AcknowledgeView.as_view()),
    path("budgets/<uuid:budget_id>", v.BudgetDetailView.as_view()),
    path("budgets/<uuid:budget_id>/transactions", v.TransactionsView.as_view()),
    path("budget-alerts", v.AlertListView.as_view()),
    path("budget-alerts/<uuid:alert_id>/seen", v.AlertSeenView.as_view()),
]
