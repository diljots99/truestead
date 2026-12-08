from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.ingestion.infrastructure"
    label = "ingestion"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from pfm.common.middleware import set_bearer_tenant_resolver
        from pfm.ingestion.application.assistant import tenant_of
        from pfm.ingestion.infrastructure import registration

        registration.register_builtins()
        set_bearer_tenant_resolver(tenant_of)
