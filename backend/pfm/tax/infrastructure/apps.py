from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.tax.infrastructure"
    label = "tax"
    default_auto_field = "django.db.models.BigAutoField"
