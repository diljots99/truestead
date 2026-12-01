from django.urls import path

from pfm.ledger.api import accounts, categories, corrections, entries, reports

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
    path("transactions", entries.TransactionView.as_view(), name="transactions"),
    path("entries", entries.EntryListView.as_view(), name="entries"),
    path("entries/<uuid:entry_id>", entries.EntryDetailView.as_view(), name="entry"),
    path("entries/<uuid:entry_id>/post", entries.EntryPostView.as_view(), name="entry-post"),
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
    path("category-tags", categories.CategoryTagView.as_view(), name="category-tags"),
    path("categories", categories.CategoryListView.as_view(), name="categories"),
    path("categories/<uuid:category_id>", categories.CategoryDetailView.as_view(), name="category"),
    path("reports/trial-balance", reports.TrialBalanceView.as_view(), name="trial-balance"),
    path("reports/category-totals", reports.CategoryTotalsView.as_view(), name="category-totals"),
]
