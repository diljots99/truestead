from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from pfm.common.api.schema import CachedSpectacularAPIView

urlpatterns = [
    path("api/v1/schema", CachedSpectacularAPIView.as_view(), name="schema"),
    path("api/v1/", include("pfm.identity.api.urls")),
    path("api/v1/", include("pfm.documents.api.urls")),
    path("api/v1/", include("pfm.ledger.api.urls")),
    path("api/v1/", include("pfm.accounts.api.urls")),
    path("api/v1/", include("pfm.ingestion.api.urls")),
    path("api/v1/", include("pfm.categorisation.api.urls")),
    path("api/v1/", include("pfm.budgets.api.urls")),
    path("api/v1/", include("pfm.insights.api.urls")),
    path("api/v1/", include("pfm.cards.api.urls")),
    path("api/v1/", include("pfm.notifications.api.urls")),
    path("api/v1/", include("pfm.obligations.api.urls")),
    path("api/v1/", include("pfm.investments.api.urls")),
    path("api/v1/", include("pfm.loans.api.urls")),
    path("api/v1/", include("pfm.reporting.api.urls")),
    path("api/v1/", include("pfm.networth.api.urls")),
    path("api/v1/", include("pfm.forecast.api.urls")),
    path("api/v1/", include("pfm.health.api.urls")),
    path("api/v1/", include("pfm.assets.api.urls")),
    path("api/v1/", include("pfm.tax.api.urls")),
    path("api/v1/", include("pfm.optimizer.api.urls")),
    path("api/v1/", include("pfm.goals.api.urls")),
    path("api/v1/", include("pfm.properties.api.urls")),
    path("api/v1/", include("pfm.insurance.api.urls")),
    path("api/v1/", include("pfm.credit.api.urls")),
    path("api/v1/", include("pfm.payroll.api.urls")),
    path("api/auth/", include("allauth.urls")),
]

if settings.ENABLE_DJANGO_ADMIN:
    urlpatterns += [path("admin/", admin.site.urls)]

if settings.ENABLE_DEBUG_TOOLBAR:  # pragma: no cover - development only, needs django-debug-toolbar
    from debug_toolbar.toolbar import debug_toolbar_urls

    urlpatterns += debug_toolbar_urls()
