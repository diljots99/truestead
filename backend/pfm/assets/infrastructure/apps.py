from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.assets.infrastructure"
    label = "assets"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Composition root: connect assets to the modules it listens to (they never import it)."""
        from pfm.assets.application import wiring

        wiring.connect()
