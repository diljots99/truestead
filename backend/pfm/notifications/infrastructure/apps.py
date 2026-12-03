from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.notifications.infrastructure"
    label = "notifications"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Composition root: register the channel adapters."""
        from pfm.notifications.application import ports
        from pfm.notifications.infrastructure.channels.email import EmailChannel
        from pfm.notifications.infrastructure.channels.in_app import InAppChannel
        from pfm.notifications.infrastructure.channels.telegram import TelegramChannel
        from pfm.notifications.infrastructure.channels.web_push import WebPushChannel

        ports.register_provider("in_app", InAppChannel())
        ports.register_provider("email", EmailChannel())
        ports.register_provider("telegram", TelegramChannel())
        ports.register_provider("web_push", WebPushChannel())
