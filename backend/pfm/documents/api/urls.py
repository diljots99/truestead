from django.urls import path

from pfm.documents.api import link_views, views

urlpatterns = [
    path("document-types", views.DocumentTypesView.as_view(), name="document-types"),
    path("documents", views.DocumentListView.as_view(), name="documents"),
    path("documents/<uuid:document_id>", views.DocumentDetailView.as_view(), name="document"),
    path(
        "documents/<uuid:document_id>/content",
        views.DocumentContentView.as_view(),
        name="document-content",
    ),
    path(
        "document-quarantine/<uuid:document_id>",
        views.QuarantineDismissView.as_view(),
        name="document-quarantine",
    ),
    path(
        "documents/<uuid:document_id>/links",
        link_views.DocumentLinksView.as_view(),
        name="document-links",
    ),
    path(
        "document-links/<uuid:link_id>",
        link_views.DocumentLinkView.as_view(),
        name="document-link",
    ),
    path(
        "records/<str:target_type>/<uuid:target_id>/documents",
        link_views.RecordDocumentsView.as_view(),
        name="record-documents",
    ),
]
