from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.obligations.infrastructure"
    label = "obligations"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Composition root: subscribe to the ledger and register link targets."""
        from pfm.obligations.application import wiring

        wiring.connect()
