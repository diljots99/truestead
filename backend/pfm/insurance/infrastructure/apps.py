from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.insurance.infrastructure"
    label = "insurance"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Composition root: register what insurance gives other modules (they never import it)."""
        from pfm.insurance.application import link_targets, seed

        link_targets.register_all()
        seed.connect()

        # what this module holds or owes, for the net-worth dashboard (F07 research R2)
        from pfm.common import registry
        from pfm.insurance.application.networth_adapter import InsuranceContributor

        registry.register_contributor(InsuranceContributor())
