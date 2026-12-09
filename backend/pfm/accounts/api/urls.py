from django.urls import path

from pfm.accounts.api import (
    accounts,
    coverage,
    deposits,
    institutions,
    settings,
    statements,
    transfers,
)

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
        "financial-accounts/<uuid:account_id>/upi-ids",
        accounts.AccountUpiIdsView.as_view(),
        name="financial-account-upi-ids",
    ),
    path(
        "financial-accounts/<uuid:account_id>/upi-ids/<uuid:upi_id>",
        accounts.AccountUpiIdDetailView.as_view(),
        name="financial-account-upi-id",
    ),
    path(
        "financial-accounts/<uuid:account_id>/balance",
        accounts.BalanceView.as_view(),
        name="financial-account-balance",
    ),
    path(
        "financial-accounts/<uuid:account_id>/transactions",
        accounts.TransactionsView.as_view(),
        name="financial-account-transactions",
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
    path("transfer-proposals", transfers.ProposalListView.as_view(), name="transfer-proposals"),
    path(
        "transfer-proposals/refresh",
        transfers.ProposalRefreshView.as_view(),
        name="transfer-proposals-refresh",
    ),
    path(
        "transfer-proposals/bulk-confirm",
        transfers.BulkConfirmView.as_view(),
        name="transfer-proposals-bulk-confirm",
    ),
    path(
        "transfer-proposals/<uuid:proposal_id>/confirm",
        transfers.ProposalConfirmView.as_view(),
        name="transfer-proposal-confirm",
    ),
    path(
        "transfer-proposals/<uuid:proposal_id>/dismiss",
        transfers.ProposalDismissView.as_view(),
        name="transfer-proposal-dismiss",
    ),
    path("transfer-matches", transfers.MatchListView.as_view(), name="transfer-matches"),
    path(
        "transfer-matches/<uuid:match_id>/review",
        transfers.MatchReviewView.as_view(),
        name="transfer-match-review",
    ),
    path(
        "transfer-matches/<uuid:match_id>/unlink",
        transfers.MatchUnlinkView.as_view(),
        name="transfer-match-unlink",
    ),
    path(
        "outside-transfers", transfers.OutsideTransferListView.as_view(), name="outside-transfers"
    ),
    path(
        "outside-transfers/<uuid:entry_id>/classify",
        transfers.OutsideTransferClassifyView.as_view(),
        name="outside-transfer-classify",
    ),
    path("settings/accounts", settings.AccountSettingsView.as_view(), name="account-settings"),
    path(
        "financial-accounts/<uuid:account_id>/coverage",
        coverage.AccountCoverageView.as_view(),
        name="financial-account-coverage",
    ),
    path("coverage", coverage.CoverageGapsView.as_view(), name="coverage"),
    path("deposits", deposits.DepositCreateView.as_view(), name="deposits"),
    path("deposits/<uuid:account_id>", deposits.DepositDetailView.as_view(), name="deposit"),
    path(
        "deposits/<uuid:account_id>/interest-credits",
        deposits.InterestCreditView.as_view(),
        name="deposit-interest",
    ),
    path(
        "deposits/<uuid:account_id>/maturity",
        deposits.MaturityView.as_view(),
        name="deposit-maturity",
    ),
    path(
        "deposits/<uuid:account_id>/renewal",
        deposits.RenewalView.as_view(),
        name="deposit-renewal",
    ),
]
