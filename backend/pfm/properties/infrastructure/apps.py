from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.properties.infrastructure"
    label = "properties"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from pfm.properties.infrastructure import wiring

        wiring.register()
