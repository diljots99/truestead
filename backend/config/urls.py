from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView

from pfm.documents.api.views import DocumentContentView

urlpatterns = [
    path("api/v1/schema", SpectacularAPIView.as_view(), name="schema"),
    path("api/v1/", include("pfm.identity.api.urls")),
    path(
        "api/v1/documents/<uuid:document_id>/content",
        DocumentContentView.as_view(),
        name="document-content",
    ),
    path("api/v1/", include("pfm.ledger.api.urls")),
    path("api/v1/", include("pfm.accounts.api.urls")),
    path("accounts/", include("allauth.urls")),
]
