from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.insights.infrastructure"
    label = "insights"
    default_auto_field = "django.db.models.BigAutoField"
