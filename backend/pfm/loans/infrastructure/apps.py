from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.loans.infrastructure"
    label = "loans"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Composition root: connect loans to the modules it listens to (they never import it)."""
        from pfm.loans.application import wiring

        wiring.connect()
