from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.audit.infrastructure"
    label = "audit"
    default_auto_field = "django.db.models.BigAutoField"
