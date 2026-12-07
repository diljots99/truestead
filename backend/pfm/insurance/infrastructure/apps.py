from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.insurance.infrastructure"
    label = "insurance"
    default_auto_field = "django.db.models.BigAutoField"
