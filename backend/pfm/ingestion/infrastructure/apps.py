from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.ingestion.infrastructure"
    label = "ingestion"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from pfm.ingestion.infrastructure import registration

        registration.register_builtins()
