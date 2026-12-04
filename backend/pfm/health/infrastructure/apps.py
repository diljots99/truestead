from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.health.infrastructure"
    label = "health"
    default_auto_field = "django.db.models.BigAutoField"
