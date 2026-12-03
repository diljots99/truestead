from django.urls import path

from pfm.loans.api import views as v

L = "loans/<uuid:loan_id>"
urlpatterns = [
    path("loans", v.LoansView.as_view(), name="loans"),
    path("loans/totals", v.TotalsView.as_view(), name="loan-totals"),
    path("loan-settings", v.SettingsView.as_view(), name="loan-settings"),
    path(L, v.LoanDetailView.as_view(), name="loan"),
    path(f"{L}/reveal-number", v.RevealView.as_view()),
    path(f"{L}/close", v.CloseView.as_view()),
    path(f"{L}/reopen", v.ReopenView.as_view()),
    path(f"{L}/disbursals", v.DisbursalsView.as_view()),
    path(f"{L}/repayments", v.RepaymentsView.as_view(), name="loan-repayments"),
    path(f"{L}/repayments/<uuid:repayment_id>/correct-split", v.CorrectSplitView.as_view()),
    path(f"{L}/expected-emis", v.ExpectedView.as_view()),
    path(f"{L}/charges", v.ChargesView.as_view()),
    path(f"{L}/terms", v.TermsView.as_view()),
    path(f"{L}/schedule", v.ScheduleView.as_view()),
    path("calculators/part-payment", v.CalculatorView.as_view(), {"which": "part-payment"}),
    path("calculators/foreclosure", v.CalculatorView.as_view(), {"which": "foreclosure"}),
    path(f"{L}/pledges", v.PledgesView.as_view()),
    path(f"{L}/pledges/<uuid:pledge_id>/release", v.PledgeReleaseView.as_view()),
    path(f"{L}/ltv", v.LtvView.as_view()),
    path(f"{L}/private-terms", v.PrivateTermsView.as_view()),
    path(f"{L}/commitment-guidance", v.GuidanceView.as_view()),
    path(f"{L}/interest-due", v.InterestDueView.as_view()),
    path(f"{L}/refinance", v.RefinanceView.as_view()),
    path(f"{L}/history", v.HistoryView.as_view()),
    path(f"{L}/tax-summary", v.TaxView.as_view()),
    path(f"{L}/interest-certificates", v.CertificatesView.as_view()),
    path("soas/<uuid:soa_id>", v.SoaDetailView.as_view()),
    path("soas/<uuid:soa_id>/matches/propose", v.ProposeView.as_view()),
    path("soas/<uuid:soa_id>/matches/confirm", v.ConfirmView.as_view()),
    path("soas/<uuid:soa_id>/rows/<uuid:row_id>/resolve", v.ResolveRowView.as_view()),
    path(f"{L}/soas", v.SoasView.as_view()),
]
