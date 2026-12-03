from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.categorisation.infrastructure"
    label = "categorisation"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from pfm.categorisation.application import registration

        registration.register()
