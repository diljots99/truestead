from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.ledger.infrastructure"
    label = "ledger"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from pfm.identity.application.membership import on_household_created
        from pfm.ledger.application.bootstrap import bootstrap_household

        on_household_created(bootstrap_household)
