from django.urls import path

from pfm.ledger.api import accounts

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
]
