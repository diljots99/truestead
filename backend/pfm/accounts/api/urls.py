from django.urls import path

from pfm.accounts.api import accounts, institutions, statements

urlpatterns = [
    path("institutions", institutions.InstitutionListView.as_view(), name="institutions"),
    path("financial-accounts", accounts.AccountListView.as_view(), name="financial-accounts"),
    path(
        "financial-accounts/duplicate-check",
        accounts.DuplicateCheckView.as_view(),
        name="financial-account-duplicate-check",
    ),
    path(
        "financial-accounts/<uuid:account_id>",
        accounts.AccountDetailView.as_view(),
        name="financial-account",
    ),
    path(
        "financial-accounts/<uuid:account_id>/balance",
        accounts.BalanceView.as_view(),
        name="financial-account-balance",
    ),
    path(
        "financial-accounts/<uuid:account_id>/opening-balance",
        accounts.OpeningBalanceView.as_view(),
        name="financial-account-opening-balance",
    ),
    path(
        "financial-accounts/<uuid:account_id>/reveal-number",
        accounts.RevealNumberView.as_view(),
        name="financial-account-reveal",
    ),
    path(
        "financial-accounts/<uuid:account_id>/holdings",
        accounts.HoldingsView.as_view(),
        name="financial-account-holdings",
    ),
    path("statements", statements.StatementListView.as_view(), name="statements"),
    path(
        "statements/<uuid:statement_id>", statements.StatementDetailView.as_view(), name="statement"
    ),
    path(
        "statements/<uuid:statement_id>/document",
        statements.StatementDocumentView.as_view(),
        name="statement-document",
    ),
    path(
        "statements/<uuid:statement_id>/lines",
        statements.StatementLinesView.as_view(),
        name="statement-lines",
    ),
    path(
        "statements/<uuid:statement_id>/cleared-marks",
        statements.ClearedMarksView.as_view(),
        name="statement-marks",
    ),
    path(
        "statements/<uuid:statement_id>/missing-entry",
        statements.MissingEntryView.as_view(),
        name="statement-missing-entry",
    ),
    path(
        "statements/<uuid:statement_id>/reconcile",
        statements.ReconcileView.as_view(),
        name="statement-reconcile",
    ),
    path(
        "statements/<uuid:statement_id>/unreconcile",
        statements.UnreconcileView.as_view(),
        name="statement-unreconcile",
    ),
]
