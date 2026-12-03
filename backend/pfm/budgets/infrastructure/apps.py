from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.budgets.infrastructure"
    label = "budgets"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from pfm.budgets.application import registration

        registration.register()
