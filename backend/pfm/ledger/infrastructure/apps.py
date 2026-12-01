from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.ledger.infrastructure"
    label = "ledger"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from pfm.identity.application.membership import on_household_created
        from pfm.ledger.application.bootstrap import bootstrap_household, register_bootstrap_step
        from pfm.ledger.application.categories import seed_categories

        register_bootstrap_step(seed_categories)
        on_household_created(bootstrap_household)
