from django.urls import path

from pfm.health.api import history as h
from pfm.health.api import score as s
from pfm.health.api import settings as st

urlpatterns = [
    path("health-score", s.ScoreView.as_view()),
    path("health-score/summary", s.SummaryView.as_view()),
    path("health-score/components/<str:component_key>", s.ComponentView.as_view()),
    path("health-score/history", h.HistoryView.as_view()),
    path("health-score/history/<str:month>", h.MonthView.as_view()),
    path("health-score/history/<str:month>/explanation", h.ExplanationView.as_view()),
    path("health-score/settings", st.SettingsView.as_view()),
    path("health-score/settings/reset", st.ResetView.as_view()),
    path("health-score/settings/versions", st.VersionsView.as_view()),
]
