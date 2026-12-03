from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.networth.infrastructure"
    label = "networth"
    default_auto_field = "django.db.models.BigAutoField"
