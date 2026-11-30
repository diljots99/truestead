from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.identity.infrastructure"
    label = "identity"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from pfm.common.middleware import set_tenant_resolver
        from pfm.identity.application.membership import resolve_request_tenant

        set_tenant_resolver(resolve_request_tenant)
