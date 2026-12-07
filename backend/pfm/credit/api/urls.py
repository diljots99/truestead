from django.urls import URLPattern, path

from pfm.credit.api import views as v

urlpatterns: list[URLPattern] = [
    path("credit/overview", v.OverviewView.as_view()),
    path("credit/reports", v.ReportsView.as_view()),
    path("credit/reports/<uuid:report_id>", v.ReportView.as_view()),
    path("credit/reports/<uuid:report_id>/reassign", v.ReassignView.as_view()),
    path("credit/reports/<uuid:report_id>/rerun-reading", v.RerunView.as_view()),
    path("credit/reports/<uuid:report_id>/recheck", v.RecheckView.as_view()),
    path("credit/reports/<uuid:report_id>/personal-details", v.PersonalDetailsView.as_view()),
    path("credit/reports/<uuid:report_id>/personal-details/reveal", v.RevealView.as_view()),
    path("credit/reports/<uuid:report_id>/external-preview", v.ExternalPreviewView.as_view()),
    path(
        "credit/reports/<uuid:report_id>/external-submissions", v.ExternalSubmissionsView.as_view()
    ),
    path("credit/reports/<uuid:report_id>/accounts", v.ReportAccountsView.as_view()),
    path("credit/reports/<uuid:report_id>/enquiries", v.ReportEnquiriesView.as_view()),
    path("credit/report-accounts/<uuid:account_id>", v.AccountView.as_view()),
    path(
        "credit/report-accounts/<uuid:account_id>/bureau-comparison",
        v.BureauComparisonView.as_view(),
    ),
    path("credit/report-accounts/<uuid:account_id>/candidates", v.CandidatesView.as_view()),
    path("credit/report-accounts/<uuid:account_id>/link", v.LinkView.as_view()),
    path("credit/report-accounts/<uuid:account_id>/not-mine", v.NotMineView.as_view()),
    path(
        "credit/report-accounts/<uuid:account_id>/expected-absent", v.ExpectedAbsentView.as_view()
    ),
    path("credit/report-accounts/<uuid:account_id>/prefill", v.PrefillView.as_view()),
    path("credit/enquiries", v.EnquiriesView.as_view()),
    path("credit/enquiries/<uuid:enquiry_id>/mark", v.EnquiryMarkView.as_view()),
    path("credit/flags", v.FlagsView.as_view()),
    path("credit/flags/<uuid:flag_id>", v.FlagView.as_view()),
    path("credit/history", v.HistoryView.as_view()),
    path("credit/differences", v.DifferencesView.as_view()),
    path("credit/disputes", v.DisputesView.as_view()),
    path("credit/disputes/<uuid:dispute_id>", v.DisputeView.as_view()),
    path("credit/suggestions", v.SuggestionsView.as_view()),
    path("credit/suggestions/<uuid:suggestion_id>", v.SuggestionView.as_view()),
    path("credit/settings", v.SettingsView.as_view()),
    path("credit/lender-aliases", v.AliasesView.as_view()),
    path("credit/lender-aliases/<uuid:alias_id>", v.AliasView.as_view()),
]
