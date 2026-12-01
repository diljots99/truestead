import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("truestead")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks(["pfm.ledger.infrastructure"])

app.conf.beat_schedule = {
    "ledger-generate-expected-entries": {
        "task": "ledger.generate_expected_entries",
        "schedule": 24 * 60 * 60,
    },
}
