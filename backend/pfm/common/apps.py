from django.apps import AppConfig


class CommonConfig(AppConfig):
    name = "pfm.common"
    label = "common"
    default_auto_field = "django.db.models.BigAutoField"
