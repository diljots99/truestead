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
        "documents/<uuid:document_id>/extraction",
        views.ExtractionRetryView.as_view(),
        name="document-extraction",
    ),
    path(
        "documents/<uuid:document_id>/open", views.DocumentOpenView.as_view(), name="document-open"
    ),
    path(
        "documents/<uuid:document_id>/pages/<int:page>",
        views.DocumentPageView.as_view(),
        name="document-page",
    ),
    path(
        "documents/<uuid:document_id>/download",
        views.DocumentDownloadView.as_view(),
        name="document-download",
    ),
    path("documents/<uuid:document_id>/unlock", views.UnlockView.as_view(), name="document-unlock"),
    path("file-passwords", views.SavedPasswordsView.as_view(), name="file-passwords"),
    path(
        "file-passwords/<uuid:password_id>",
        views.SavedPasswordView.as_view(),
        name="file-password",
    ),
    path("document-vault/health", views.HealthView.as_view(), name="document-health"),
    path("document-vault/expiries", views.ExpiriesView.as_view(), name="document-expiries"),
    path(
        "documents/<uuid:document_id>/deletion-impact",
        views.DeletionImpactView.as_view(),
        name="document-deletion-impact",
    ),
    path("document-bin", views.BinListView.as_view(), name="document-bin"),
    path(
        "document-bin/<uuid:document_id>/restore",
        views.BinRestoreView.as_view(),
        name="document-bin-restore",
    ),
    path(
        "document-bin/<uuid:document_id>", views.BinPurgeView.as_view(), name="document-bin-purge"
    ),
    path("document-exports", views.ExportRequestView.as_view(), name="document-exports"),
    path("document-exports/<str:token>", views.ExportStreamView.as_view(), name="document-export"),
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
