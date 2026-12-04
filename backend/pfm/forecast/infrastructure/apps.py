from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.forecast.infrastructure"
    label = "forecast"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from pfm.forecast.infrastructure import (
            models,  # noqa: F401  (load the tables)
            wiring,
        )

        wiring.register()
