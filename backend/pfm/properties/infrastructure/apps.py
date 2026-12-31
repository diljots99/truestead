from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.properties.infrastructure"
    label = "properties"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from pfm.properties.infrastructure import wiring

        wiring.register()

        # what this module holds or owes, for the net-worth dashboard (F07 research R2)
        from pfm.common import registry
        from pfm.properties.application.networth_adapter import PropertiesContributor

        registry.register_contributor(PropertiesContributor())
