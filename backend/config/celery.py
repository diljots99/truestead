import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("truestead")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks(
    [
        "pfm.ledger.infrastructure",
        "pfm.accounts.infrastructure",
        "pfm.documents.infrastructure",
        "pfm.ingestion.infrastructure",
        "pfm.notifications.infrastructure",
        "pfm.obligations.infrastructure",
    ]
)

app.conf.task_routes = {"documents.extract_text": {"queue": "extraction"}}
app.conf.beat_schedule = {
    "ingestion-collect-mail": {
        "task": "ingestion.collect_mail",
        "schedule": int(os.environ.get("MAIL_COLLECTION_INTERVAL_MINUTES") or 15) * 60,
    },
    "accounts-verify-reconciled-statements": {
        "task": "accounts.verify_reconciled_statements",
        "schedule": 24 * 60 * 60,
    },
    "cards-refresh-bill-statuses": {
        "task": "cards.refresh_bill_statuses",
        "schedule": 24 * 60 * 60,
    },
    "accounts-sweep-transfer-matching": {
        "task": "accounts.sweep_transfer_matching",
        "schedule": 24 * 60 * 60,
    },
    "documents-fixity-check": {"task": "documents.fixity_check", "schedule": 24 * 60 * 60},
    "documents-reindex": {"task": "documents.reindex", "schedule": 24 * 60 * 60},
    "documents-purge-due": {"task": "documents.purge_due", "schedule": 24 * 60 * 60},
    "documents-backup-run": {"task": "documents.backup_run", "schedule": 24 * 60 * 60},
    "documents-orphan-sweep": {"task": "documents.orphan_sweep", "schedule": 24 * 60 * 60},
    "ledger-generate-expected-entries": {
        "task": "ledger.generate_expected_entries",
        "schedule": 24 * 60 * 60,
    },
    "notifications-dispatch-tick": {"task": "notifications.dispatch_tick", "schedule": 5 * 60},
    "notifications-purge-old": {"task": "notifications.purge_old", "schedule": 24 * 60 * 60},
    "obligations-generate-occurrences": {
        "task": "obligations.generate_occurrences",
        "schedule": 24 * 60 * 60,
    },
    "obligations-autopay-check": {"task": "obligations.autopay_check", "schedule": 24 * 60 * 60},
    "obligations-subscription-check": {
        "task": "obligations.subscription_check",
        "schedule": 24 * 60 * 60,
    },
}
