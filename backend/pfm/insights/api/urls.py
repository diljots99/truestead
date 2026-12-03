from django.urls import path

from pfm.insights.api import views as v

urlpatterns = [
    path("recurring-proposals", v.RecurringListView.as_view()),
    path("recurring-proposals/run", v.RecurringRunView.as_view()),
    path("recurring-proposals/<uuid:proposal_id>/accept", v.RecurringAcceptView.as_view()),
    path("recurring-proposals/<uuid:proposal_id>/dismiss", v.RecurringDismissView.as_view()),
    path("spending-alerts", v.SpendingAlertListView.as_view()),
    path("spending-alerts/<uuid:alert_id>/dismiss", v.SpendingAlertDismissView.as_view()),
    path("spending-alerts/<uuid:alert_id>/expected", v.SpendingAlertExpectedView.as_view()),
    path("insights/settings", v.InsightSettingsView.as_view()),
    path("upi/summary", v.UpiSummaryView.as_view()),
    path("upi/breakdown", v.UpiBreakdownView.as_view()),
    path("upi/transactions", v.UpiTransactionsView.as_view()),
]
