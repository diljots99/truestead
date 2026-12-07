from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.goals.infrastructure"
    label = "goals"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from pfm.goals.infrastructure import wiring

        wiring.register()
