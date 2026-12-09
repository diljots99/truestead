from django.urls import path

from pfm.ledger.api import (
    accounts,
    categories,
    corrections,
    entries,
    evidence,
    general_ledger,
    periods,
    recurring,
    reports,
)

urlpatterns = [
    path("ledger-accounts", accounts.LedgerAccountListView.as_view(), name="ledger-accounts"),
    path(
        "ledger-accounts/<uuid:account_id>",
        accounts.LedgerAccountDetailView.as_view(),
        name="ledger-account",
    ),
    path(
        "ledger-accounts/<uuid:account_id>/balance",
        accounts.AccountBalanceView.as_view(),
        name="ledger-account-balance",
    ),
    path(
        "ledger-accounts/<uuid:account_id>/opening-balance",
        accounts.OpeningBalanceView.as_view(),
        name="ledger-account-opening-balance",
    ),
    path("transactions", entries.TransactionView.as_view(), name="transactions"),
    path("transactions/split-preview", entries.SplitPreviewView.as_view(), name="split-preview"),
    path("entries", entries.EntryListView.as_view(), name="entries"),
    path("entries/<uuid:entry_id>", entries.EntryDetailView.as_view(), name="entry"),
    path("entries/<uuid:entry_id>/post", entries.EntryPostView.as_view(), name="entry-post"),
    path("entries/<uuid:entry_id>/links", entries.EntryLinkView.as_view(), name="entry-links"),
    path(
        "entries/<uuid:entry_id>/corrections",
        corrections.CorrectionView.as_view(),
        name="entry-corrections",
    ),
    path(
        "entries/<uuid:entry_id>/reclassifications",
        corrections.ReclassificationView.as_view(),
        name="entry-reclassifications",
    ),
    path("entries/<uuid:entry_id>/audit", corrections.EntryAuditView.as_view(), name="entry-audit"),
    path("recurring-items", recurring.RecurringListView.as_view(), name="recurring-items"),
    path(
        "recurring-items/<uuid:item_id>",
        recurring.RecurringDetailView.as_view(),
        name="recurring-item",
    ),
    path("expected-entries", recurring.ExpectedListView.as_view(), name="expected-entries"),
    path(
        "expected-entries/<uuid:expected_id>/confirm",
        recurring.ExpectedConfirmView.as_view(),
        name="expected-confirm",
    ),
    path(
        "expected-entries/<uuid:expected_id>/skip",
        recurring.ExpectedSkipView.as_view(),
        name="expected-skip",
    ),
    path(
        "entries/<uuid:entry_id>/attachments",
        evidence.AttachmentView.as_view(),
        name="entry-attachments",
    ),
    path("entries/<uuid:entry_id>/notes", evidence.NoteView.as_view(), name="entry-notes"),
    path("entries/<uuid:entry_id>/status", evidence.EntryStatusView.as_view(), name="entry-status"),
    path("settings/period-locking", periods.PeriodLockingView.as_view(), name="period-locking"),
    path("periods", periods.PeriodListView.as_view(), name="periods"),
    path("periods/<str:month>/lock", periods.PeriodLockView.as_view(), name="period-lock"),
    path("periods/<str:month>/unlock", periods.PeriodUnlockView.as_view(), name="period-unlock"),
    path("category-tags", categories.CategoryTagView.as_view(), name="category-tags"),
    path("categories", categories.CategoryListView.as_view(), name="categories"),
    path("categories/<uuid:category_id>", categories.CategoryDetailView.as_view(), name="category"),
    path("general-ledger", general_ledger.GeneralLedgerView.as_view(), name="general-ledger"),
    path("reports/trial-balance", reports.TrialBalanceView.as_view(), name="trial-balance"),
    path("reports/category-totals", reports.CategoryTotalsView.as_view(), name="category-totals"),
]
