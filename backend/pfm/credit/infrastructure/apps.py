from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.credit.infrastructure"
    label = "credit"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Composition root: register what credit gives other modules (they never import it)."""
        from pfm.credit.application import link_targets

        link_targets.register_all()
