from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView

from pfm.documents.api.views import DocumentContentView
from pfm.identity.api.people import PeopleListView

urlpatterns = [
    path("api/v1/schema", SpectacularAPIView.as_view(), name="schema"),
    path("api/v1/people", PeopleListView.as_view(), name="people"),
    path(
        "api/v1/documents/<uuid:document_id>/content",
        DocumentContentView.as_view(),
        name="document-content",
    ),
    path("api/v1/", include("pfm.ledger.api.urls")),
    path("accounts/", include("allauth.urls")),
]
