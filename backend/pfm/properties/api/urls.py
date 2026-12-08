from django.urls import path

from pfm.properties.api import views as v

urlpatterns = [
    path("properties", v.PropertyListView.as_view()),
    path("properties/<uuid:property_id>", v.PropertyDetailView.as_view()),
    path("properties/<uuid:property_id>/units", v.UnitsView.as_view()),
    path("properties/<uuid:property_id>/shares", v.SharesView.as_view()),
    path("properties/<uuid:property_id>/tenancies", v.TenancyCreateView.as_view()),
    path("tenancies/<uuid:tenancy_id>", v.TenancyView.as_view()),
    path("tenancies/<uuid:tenancy_id>/late-fee-rule", v.LateFeeRuleView.as_view()),
    path("tenancies/<uuid:tenancy_id>/rent-receipts", v.RentReceiptsView.as_view()),
    path("tenancies/<uuid:tenancy_id>/rent", v.RentView.as_view()),
    path("tenancies/<uuid:tenancy_id>/rent-matches", v.MatchView.as_view()),
    path("tenancies/<uuid:tenancy_id>/rent-matches/reverse", v.UnmatchView.as_view()),
    path("tenancies/<uuid:tenancy_id>/deposit", v.DepositView.as_view()),
    path("tenancies/<uuid:tenancy_id>/move-out", v.MoveOutView.as_view()),
    path("tenancies/<uuid:tenancy_id>/move-out/settle", v.SettleView.as_view()),
    path("properties/<uuid:property_id>/meters", v.MetersView.as_view()),
    path("meters/<uuid:meter_id>/readings", v.ReadingsView.as_view()),
    path("properties/<uuid:property_id>/utility-billing", v.UtilityBillingView.as_view()),
    path("tenancies/<uuid:tenancy_id>/bills", v.BillsView.as_view()),
    path("bills/<uuid:bill_id>/issue", v.BillIssueView.as_view()),
    path("bills/<uuid:bill_id>/void", v.BillVoidView.as_view()),
    path("properties/<uuid:property_id>/tickets", v.TicketsView.as_view()),
    path("tickets/<uuid:ticket_id>", v.TicketDetailView.as_view()),
    path("tickets/<uuid:ticket_id>/transition", v.TicketTransitionView.as_view()),
    path("staff", v.StaffListView.as_view()),
    path("vendors", v.VendorsView.as_view()),
    path("properties/<uuid:property_id>/pnl", v.PnlView.as_view()),
]
