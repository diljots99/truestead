from django.urls import path

from pfm.investments.api import views as v

H = "investments/holdings/<uuid:holding_id>"
urlpatterns = [
    path("investments/portfolio", v.PortfolioView.as_view(), name="invest-portfolio"),
    path("investments/holdings", v.HoldingsView.as_view(), name="invest-holdings"),
    path(H, v.HoldingDetailView.as_view(), name="invest-holding"),
    path(f"{H}/lots", v.LotsView.as_view()),
    path(f"{H}/valuation", v.ValuationView.as_view()),
    path(f"{H}/shares", v.SharesView.as_view()),
    path(f"{H}/reveal-identifier", v.RevealIdentifierView.as_view()),
    path(f"{H}/stated-values", v.StatedValuesView.as_view()),
    path("investments/transactions", v.TransactionsView.as_view(), name="invest-transactions"),
    path("investments/transactions/<uuid:transaction_id>/reverse", v.ReverseView.as_view()),
    path("investments/corporate-actions", v.CorporateActionsView.as_view()),
    path("investments/reallocations", v.ReallocationsView.as_view()),
    path("investments/reallocations/<uuid:holding_id>/apply", v.ReallocationApplyView.as_view()),
    path("investments/instruments", v.InstrumentSearchView.as_view()),
    path("investments/prices/status", v.PricesStatusView.as_view()),
    path("investments/returns", v.ReturnsView.as_view(), name="invest-returns"),
    path("investments/allocation", v.AllocationView.as_view(), name="invest-allocation"),
    path("investments/allocation/target", v.AllocationTargetView.as_view()),
    path("investments/retirement", v.RetirementView.as_view()),
    path("investments/metal-items", v.MetalItemsView.as_view()),
    path("investments/metal-items/<uuid:item_id>/pledge", v.PledgeView.as_view()),
    path("investments/metal-items/<uuid:item_id>/release", v.ReleaseView.as_view()),
    path("investments/sips", v.SipsView.as_view()),
    path("investments/sips/<uuid:sip_id>", v.SipDetailView.as_view()),
    path("investments/discrepancies", v.DiscrepanciesView.as_view()),
    path(
        "investments/discrepancies/<uuid:discrepancy_id>/resolve",
        v.DiscrepancyResolveView.as_view(),
    ),
    path("investments/cash-legs", v.CashLegsView.as_view()),
    path("investments/cash-legs/<uuid:transaction_id>/match", v.CashLegMatchView.as_view()),
    path("investments/cash-legs/<uuid:transaction_id>/unmatch", v.CashLegUnmatchView.as_view()),
    path("investments/reports/realised-gains", v.RealisedGainsView.as_view()),
    path("investments/reports/foreign-assets", v.ForeignAssetsView.as_view()),
]
