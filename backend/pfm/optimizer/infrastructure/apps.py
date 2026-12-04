from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.optimizer.infrastructure"
    label = "optimizer"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from pfm.optimizer.infrastructure import (
            models,  # noqa: F401  (load the tables)
            wiring,
        )

        wiring.register()
