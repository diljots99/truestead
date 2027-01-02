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
        "pfm.categorisation.infrastructure",
        "pfm.budgets.infrastructure",
        "pfm.insights.infrastructure",
        "pfm.networth.infrastructure",
        "pfm.forecast.infrastructure",
        "pfm.health.infrastructure",
        "pfm.tax.infrastructure",
        "pfm.goals.infrastructure",
        "pfm.properties.infrastructure",
        "pfm.insurance.infrastructure",
        "pfm.credit.infrastructure",
    ]
)

app.conf.task_routes = {"documents.extract_text": {"queue": "extraction"}}
app.conf.beat_schedule = {
    "properties-nightly": {"task": "properties.nightly", "schedule": 24 * 60 * 60},
    "insurance-evaluate": {"task": "insurance.evaluate", "schedule": 24 * 60 * 60},
    "insurance-verify-payments": {"task": "insurance.verify_payments", "schedule": 24 * 60 * 60},
    "goals-emergency-snapshots": {
        "task": "goals.snapshot_emergency_funds",
        "schedule": 24 * 60 * 60,
    },
    "goals-nightly-sweep": {"task": "goals.nightly_sweep", "schedule": 24 * 60 * 60},
    "health-month-end-snapshots": {
        "task": "health.month_end_snapshots",
        "schedule": 24 * 60 * 60,
    },
    "ingestion-collect-mail": {
        "task": "ingestion.collect_mail",
        "schedule": int(os.environ.get("MAIL_COLLECTION_INTERVAL_MINUTES") or 15) * 60,
    },
    "accounts-verify-reconciled-statements": {
        "task": "accounts.verify_reconciled_statements",
        "schedule": 24 * 60 * 60,
    },
    "loans-nightly": {"task": "loans.nightly", "schedule": 24 * 60 * 60},
    "assets-nightly": {"task": "assets.nightly", "schedule": 24 * 60 * 60},
    "cards-refresh-bill-statuses": {
        "task": "cards.refresh_bill_statuses",
        "schedule": 24 * 60 * 60,
    },
    "investments-nightly": {"task": "investments.nightly", "schedule": 24 * 60 * 60},
    "investments-prices": {"task": "investments.fetch_prices", "schedule": 6 * 60 * 60},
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
    "categorisation-sweep-uncategorised": {
        "task": "categorisation.sweep_uncategorised",
        "schedule": 5 * 60,
    },
    "categorisation-purge-attempts": {
        "task": "categorisation.purge_attempts",
        "schedule": 24 * 60 * 60,
    },
    "budgets-nightly-alert-pass": {"task": "budgets.nightly_alert_pass", "schedule": 24 * 60 * 60},
    "networth-purge-view-marks": {"task": "networth.purge_view_marks", "schedule": 24 * 60 * 60},
    "forecast-nightly": {"task": "forecast.nightly", "schedule": 24 * 60 * 60},
    "forecast-checkpoint": {"task": "forecast.checkpoint", "schedule": 7 * 24 * 60 * 60},
    "forecast-measure": {"task": "forecast.measure", "schedule": 24 * 60 * 60},
    "forecast-retention": {"task": "forecast.retention", "schedule": 24 * 60 * 60},
    "insights-detect-recurring": {"task": "insights.detect_recurring", "schedule": 24 * 60 * 60},
    "insights-evaluate-spending-alerts": {
        "task": "insights.evaluate_spending_alerts",
        "schedule": 24 * 60 * 60,
    },
}
