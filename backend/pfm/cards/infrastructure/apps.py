from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.cards.infrastructure"
    label = "cards"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Composition root: connect cards to the modules it listens to (they never import it)."""
        from pfm.cards.application import wiring

        wiring.connect()
