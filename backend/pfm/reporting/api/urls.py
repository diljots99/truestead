from django.urls import path

from pfm.reporting.api import views as v

urlpatterns = [
    path("report-periods", v.PeriodsView.as_view(), name="report-periods"),
    path("reports/generate", v.GenerateView.as_view(), name="report-generate"),
    path("reports/drill-down", v.DrillDownView.as_view(), name="report-drill-down"),
    path("positions/net-worth", v.NetWorthView.as_view(), name="positions-net-worth"),
    path("saved-reports", v.SavedListView.as_view(), name="saved-reports"),
    path("saved-reports/<uuid:report_id>", v.SavedDetailView.as_view(), name="saved-report"),
    path("saved-reports/<uuid:report_id>/regenerate", v.RegenerateView.as_view()),
    path("report-exports", v.ExportsView.as_view(), name="report-exports"),
    path("report-exports/<uuid:export_id>", v.ExportDetailView.as_view(), name="report-export"),
    path("report-exports/<uuid:export_id>/content", v.ExportContentView.as_view()),
    path("guest-grants", v.GrantsView.as_view(), name="guest-grants"),
    path("guest-grants/<uuid:grant_id>", v.GrantDetailView.as_view()),
    path("guest-grants/<uuid:grant_id>/revoke", v.GrantRevokeView.as_view()),
    path("guest-grants/<uuid:grant_id>/access-log", v.GrantLogView.as_view()),
    path("share-links", v.LinksView.as_view(), name="share-links"),
    path("share-links/<uuid:link_id>/revoke", v.LinkRevokeView.as_view()),
    path("share-links/<uuid:link_id>/access-log", v.LinkEventsView.as_view()),
    path("guest/packs", v.GuestPacksView.as_view(), name="guest-packs"),
    path("guest/packs/<uuid:export_id>/content", v.GuestPackContentView.as_view()),
    path("public/guest-invitations/<str:token>", v.GuestInvitationView.as_view()),
    path("public/guest-invitations/<str:token>/accept", v.GuestAcceptView.as_view()),
    path("public/share-links/<str:token>/unlock", v.PublicUnlockView.as_view()),
    path("public/share-links/<str:token>/content", v.PublicContentView.as_view()),
]
