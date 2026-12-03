from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.investments.infrastructure"
    label = "investments"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Composition root: register statement kinds and hooks (investments is a leaf module)."""
        from pfm.investments.application import wiring

        wiring.connect()
