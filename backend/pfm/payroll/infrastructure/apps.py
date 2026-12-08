from django.apps import AppConfig


class Config(AppConfig):
    name = "pfm.payroll.infrastructure"
    label = "payroll"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Composition root: register the salary slip kind with statement ingestion."""
        from pfm.payroll.application import wiring

        wiring.connect()
