from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.documents.infrastructure"
    label = "documents"
    default_auto_field = "django.db.models.BigAutoField"
