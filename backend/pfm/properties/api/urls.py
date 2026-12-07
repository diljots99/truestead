from django.urls import path

from pfm.properties.api import views as v

urlpatterns = [
    path("properties", v.PropertyListView.as_view()),
    path("properties/<uuid:property_id>", v.PropertyDetailView.as_view()),
    path("properties/<uuid:property_id>/units", v.UnitsView.as_view()),
    path("properties/<uuid:property_id>/shares", v.SharesView.as_view()),
    path("properties/<uuid:property_id>/tenancies", v.TenancyCreateView.as_view()),
    path("tenancies/<uuid:tenancy_id>", v.TenancyView.as_view()),
    path("tenancies/<uuid:tenancy_id>/rent", v.RentView.as_view()),
    path("tenancies/<uuid:tenancy_id>/rent-matches", v.MatchView.as_view()),
    path("tenancies/<uuid:tenancy_id>/rent-matches/reverse", v.UnmatchView.as_view()),
    path("tenancies/<uuid:tenancy_id>/deposit", v.DepositView.as_view()),
    path("tenancies/<uuid:tenancy_id>/move-out", v.MoveOutView.as_view()),
    path("tenancies/<uuid:tenancy_id>/move-out/settle", v.SettleView.as_view()),
]
