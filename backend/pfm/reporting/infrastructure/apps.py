from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.reporting.infrastructure"
    label = "reporting"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from pfm.reporting.infrastructure import models  # noqa: F401  (load the tables and signals)
