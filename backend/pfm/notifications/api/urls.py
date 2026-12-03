from django.urls import path, re_path

from pfm.notifications.api import views as v

urlpatterns = [
    path("me/notification-settings", v.SettingsView.as_view(), name="notification-settings"),
    re_path(rf"^me/channels/(?P<channel>{v.CHANNEL_PATTERN})$", v.ChannelView.as_view()),
    re_path(
        rf"^me/channels/(?P<channel>{v.CHANNEL_PATTERN})/verification$",
        v.VerificationView.as_view(),
    ),
    path("me/web-push-subscription", v.WebPushView.as_view()),
    path("me/alerts", v.AlertsView.as_view(), name="my-alerts"),
    path("me/alerts/<uuid:notification_id>/read", v.AlertReadView.as_view()),
    path("me/delivery-history", v.DeliveryHistoryView.as_view()),
    path("notification-health", v.HealthView.as_view()),
]
