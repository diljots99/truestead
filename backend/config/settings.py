"""Truestead settings. Every environment-specific value comes from the environment (12-factor)."""

import os
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlparse

from pfm.common.db_pool import reset_session
from pfm.common.error_tracking import start_error_tracking

BASE_DIR = Path(__file__).resolve().parent.parent


def load_dotenv(path: Path) -> None:
    """Read KEY=value lines from backend/.env so `manage.py` works without extra flags.

    Real environment variables win, and a repeated key keeps its last value.
    """
    if not path.is_file():
        return
    found: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            found[key.strip()] = value.strip().strip("\"'")
    for key, value in found.items():
        os.environ.setdefault(key, value)


load_dotenv(BASE_DIR / ".env")


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None:
        raise RuntimeError(f"Missing required environment variable {name}")
    return value


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).lower() in {"1", "true", "yes", "on"}


# Opening a PostgreSQL connection costs far more than a query, so `DB_POOL=1` keeps connections
# open and shares them between requests. Off by default: a pool must not be shared by forked
# processes (Celery's prefork workers), so switch it on per web process.
DB_POOL_MAX_SIZE = int(env("DB_POOL_MAX_SIZE", "20"))


def database_from_url(url: str, *, pooled: bool = False, role: str = "") -> dict[str, object]:
    parsed = urlparse(url)
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise RuntimeError(
            f"DATABASE_URL must be a PostgreSQL URL, not {parsed.scheme or 'empty'}. Truestead's "
            "ledger rules (row-level security, triggers) are PostgreSQL-only, so SQLite cannot "
            "run it. See docs/local-development.md for a one-command local PostgreSQL."
        )
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(parsed.path.lstrip("/")) or "postgres",
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname or "",
        "PORT": str(parsed.port or ""),
        "CONN_MAX_AGE": 0,
        # With a pool, drop a connection the server has closed (for example after a restart).
        "CONN_HEALTH_CHECKS": pooled,
        "OPTIONS": {
            "connect_timeout": 5,
            # Managed databases are configured in the URL, e.g. ?sslmode=verify-full.
            **{k: v for k, v in parse_qsl(parsed.query) if k in {"sslmode", "sslrootcert"}},
            # Every connection starts as this role, and RESET ROLE returns to it.
            **({"options": f"-c role={role}"} if role else {}),
            **(
                {"pool": {"min_size": 2, "max_size": DB_POOL_MAX_SIZE, "reset": reset_session}}
                if pooled
                else {}
            ),
        },
        "TEST": {"NAME": os.environ.get("TEST_DB_NAME", "test_truestead")},
    }


DEBUG = env_bool("DJANGO_DEBUG", True)
SECRET_KEY = env("DJANGO_SECRET_KEY", "insecure-dev-only-key" if DEBUG else None)
# The Next.js app (same-site BFF) posts forms through its rewrites.
CSRF_TRUSTED_ORIGINS = [
    o for o in env("CSRF_TRUSTED_ORIGINS", "http://localhost:3000").split(",") if o
]
# The Django admin (development only) lists every model, view only except sign-in records, with no
# secrets, and a superuser reads across households (pfm/common/dev_admin.py).
# It is on in development and off unless asked for elsewhere.
ENABLE_DJANGO_ADMIN = env_bool("ENABLE_DJANGO_ADMIN", DEBUG)
ALLOWED_HOSTS = [h for h in env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",  # search vectors, GIN indexes and array fields
    "django.contrib.admin",  # development-only; see ENABLE_DJANGO_ADMIN and config/urls.py
    "rest_framework",
    "drf_spectacular",
    "allauth",
    "allauth.account",
    "allauth.mfa",
    "pfm.common",
    "pfm.identity.infrastructure",
    "pfm.audit.infrastructure",
    "pfm.documents.infrastructure",
    "pfm.ledger.infrastructure",
    "pfm.accounts.infrastructure",
    "pfm.ingestion.infrastructure",
    "pfm.categorisation.infrastructure",
    "pfm.budgets.infrastructure",
    "pfm.insights.infrastructure",
    "pfm.cards.infrastructure",
    "pfm.notifications.infrastructure",
    "pfm.obligations.infrastructure",
    "pfm.investments.infrastructure",
    "pfm.loans.infrastructure",
    "pfm.reporting.infrastructure",
    "pfm.networth.infrastructure",
    "pfm.forecast.infrastructure",
    "pfm.health.infrastructure",
    "pfm.assets.infrastructure",
    "pfm.tax.infrastructure",
    "pfm.optimizer.infrastructure",
    "pfm.goals.infrastructure",
    "pfm.properties.infrastructure",
    "pfm.insurance.infrastructure",
    "pfm.credit.infrastructure",
    "pfm.payroll.infrastructure",
]

MIDDLEWARE = [
    # First, so a load balancer can probe by IP address without being on DJANGO_ALLOWED_HOSTS.
    "pfm.common.probes.ProbeMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "pfm.common.middleware.TenantMiddleware",
]

# --- Development profiling (docs/performance/slow-apis.md). Both are off unless DEBUG is on AND
# the flag is set, so tests, CI and production never load them.
# PROFILE_REQUESTS: our own middleware (pfm/common/profiling.py) logs slow requests to a temp file.
ENABLE_PROFILING = DEBUG and env_bool("PROFILE_REQUESTS", False)
# ENABLE_DEBUG_TOOLBAR: django-debug-toolbar (a dev dependency); JSON endpoints show up in its
# history panel at /__debug__/, since it only injects its sidebar into HTML responses.
ENABLE_DEBUG_TOOLBAR = DEBUG and env_bool("ENABLE_DEBUG_TOOLBAR", False)
# A superuser's admin pages read across households (development only; never when DEBUG is off,
# even if the admin is switched on).
if ENABLE_DJANGO_ADMIN and DEBUG:
    MIDDLEWARE.insert(
        MIDDLEWARE.index("pfm.common.middleware.TenantMiddleware"),
        "pfm.common.dev_admin.DevCrossTenantAdminMiddleware",
    )
if ENABLE_PROFILING:
    MIDDLEWARE.insert(0, "pfm.common.profiling.ProfilingMiddleware")
if ENABLE_DEBUG_TOOLBAR:
    INSTALLED_APPS += ["debug_toolbar"]
    MIDDLEWARE.insert(
        1 if ENABLE_PROFILING else 0, "debug_toolbar.middleware.DebugToolbarMiddleware"
    )
    INTERNAL_IPS = ["127.0.0.1", "::1"]
    DEBUG_TOOLBAR_CONFIG = {
        # Show the toolbar for HTML pages only on request, and keep every request (including
        # JSON ones) in the history panel.
        "SHOW_TOOLBAR_CALLBACK": "pfm.common.profiling.show_toolbar",
        "RENDER_PANELS": False,
    }

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]

# DB_RUNTIME_ROLE=pfm_app makes this process work under row-level security and without DELETE on
# the ledger. Set it on the web server only: migrations and workers need the owner's role.
DATABASES = {
    "default": database_from_url(
        env("DATABASE_URL"),
        pooled=env_bool("DB_POOL", False),
        role=env("DB_RUNTIME_ROLE", ""),
    )
}
# Role the application runs as at request time. It has no DELETE on ledger tables and no
# UPDATE/DELETE on append-only tables (research R4, R8). Migrations run as the owner role.
APP_DB_ROLE = env("APP_DB_ROLE", "pfm_app")
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
LOGIN_REDIRECT_URL = "/"  # the Next.js app home, not allauth's profile page
# Every Django path sits under /api (or /admin), never beside the app's pages.
LOGIN_URL = "/api/auth/login/"
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_ADAPTER = "pfm.identity.application.signup.AccountAdapter"
# Set ALLOW_SIGNUP=0 on a server others can reach: owners are then created with create_household.
ALLOW_SIGNUP = env_bool("ALLOW_SIGNUP", True)
MFA_SUPPORTED_TYPES = ["totp", "webauthn", "recovery_codes"]
MFA_PASSKEY_LOGIN_ENABLED = True
REPORTS_REAUTH_WINDOW_SECONDS = int(os.environ.get("REPORTS_REAUTH_WINDOW_SECONDS", "300"))
# Render exports in the request when no Celery worker is configured (single-user installs, tests).
REPORTS_RENDER_INLINE = os.environ.get("REPORTS_RENDER_INLINE", "1") == "1"
ACCOUNT_REAUTHENTICATION_TIMEOUT = 300  # seconds a re-authentication counts as "recent"

# Sessions and CSRF: same-site BFF, cookies never readable by scripts (research R10).
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
# TRUST_PROXY_HEADERS=1 only behind a proxy or load balancer that sets X-Forwarded-Proto itself.
if env_bool("TRUST_PROXY_HEADERS", False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

LANGUAGE_CODE = "en-in"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "pfm.ingestion.api.platform_auth.PlatformTokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "pfm.common.problems.problem_exception_handler",
    "COERCE_DECIMAL_TO_STRING": True,
}
SPECTACULAR_SETTINGS = {
    "TITLE": "Truestead API",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
}

CELERY_BROKER_URL = env("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_TASK_ALWAYS_EAGER = env_bool("CELERY_TASK_ALWAYS_EAGER", False)

# Structured logging with an allow-list of fields: no PII or account identifiers (T100).
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"allow_list": {"()": "pfm.common.logging.AllowListFormatter"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "allow_list"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
}

# Documents (research R12): files are envelope-encrypted before they reach object storage.
# STORAGE_BACKEND is "s3" (MinIO in development) or "memory" (tests, and a laptop with no MinIO).
DOCUMENT_MASTER_KEY = env("DOCUMENT_MASTER_KEY", "")
STORAGE_BACKEND = env("STORAGE_BACKEND", "s3")
S3_ENDPOINT_URL = env("S3_ENDPOINT_URL", "http://localhost:9000")
S3_BUCKET = env("S3_BUCKET", "truestead-documents")
S3_ACCESS_KEY_ID = env("S3_ACCESS_KEY_ID", "")
S3_SECRET_ACCESS_KEY = env("S3_SECRET_ACCESS_KEY", "")
S3_REGION = env("S3_REGION", "")
# STORAGE_BACKEND=azure keeps documents in Azure Blob Storage.
AZURE_STORAGE_CONNECTION_STRING = env("AZURE_STORAGE_CONNECTION_STRING", "")
AZURE_CONTAINER = env("AZURE_CONTAINER", "truestead-documents")
DOCUMENT_MAX_BYTES = int(env("DOCUMENT_MAX_BYTES", "") or 50 * 1024 * 1024)  # 50 MB (FR-001)
# F09 document vault (research R5, R7, R11, R14, R15, R17).
DOCUMENT_SEARCH_KEY = env("DOCUMENT_SEARCH_KEY", "")
CLAMD_HOST = env("CLAMD_HOST", "")
CLAMD_PORT = int(env("CLAMD_PORT", "") or 3310)
CLAMD_TIMEOUT_SECONDS = 30
# Local development only: skip the malware scan for a one-off load of the owner's own files.
# Off by default, and ignored unless DEBUG is on. Never set it in a shared or hosted environment.
SCAN_BYPASS_LOCAL = env_bool("SCAN_BYPASS_LOCAL", False) and DEBUG
UNLOCK_GRANT_TTL_SECONDS = 30 * 60
VIEW_TOKEN_TTL_SECONDS = 15 * 60
EXPORT_TOKEN_TTL_SECONDS = 10 * 60
BIN_RETENTION_DAYS = 30
BACKUP_RETENTION_DAYS = 90
BACKUP_S3_ENDPOINT_URL = env("BACKUP_S3_ENDPOINT_URL", "")
BACKUP_S3_BUCKET = env("BACKUP_S3_BUCKET", "")
BACKUP_S3_ACCESS_KEY_ID = env("BACKUP_S3_ACCESS_KEY_ID", "")
BACKUP_S3_SECRET_ACCESS_KEY = env("BACKUP_S3_SECRET_ACCESS_KEY", "")
BACKUP_AGE_RECIPIENT = env("BACKUP_AGE_RECIPIENT", "")

# Accounts (F02): how many times a person may reveal a full account number per hour (research R4).
REVEAL_RATE_LIMIT_PER_HOUR = int(env("REVEAL_RATE_LIMIT_PER_HOUR", "5"))

# F20 credit: both owner-enabled paths that send masked report text out are off by default.
CREDIT_AI_READING_ENABLED = env_bool("CREDIT_AI_READING_ENABLED", False)
CREDIT_ASSISTANT_CONNECTOR_ENABLED = env_bool("CREDIT_ASSISTANT_CONNECTOR_ENABLED", False)
# F06 price files: "source=https://host/file,source2=https://..." (sources: amfi, exchange, nps,
# bullion, crypto, foreign). Empty means no live fetch; only these hosts are ever contacted.
INVESTMENT_PRICE_URLS = env("INVESTMENT_PRICE_URLS", "")
ACCOUNT_NUMBER_KEY_VERSION = int(env("ACCOUNT_NUMBER_KEY_VERSION", "1"))

# Short-lived server-side state (unlock grants, wrong-password counters). Redis in production
# (CACHE_URL=redis://...), process memory on a laptop.
_cache_url = env("CACHE_URL", "")
CACHES = {
    "default": (
        {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": _cache_url}
        if _cache_url
        else {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
    )
}

# --- Statement ingestion (F03): mailbox OAuth clients (read-only mail) and collection interval.
GMAIL_CLIENT_ID = env("GMAIL_CLIENT_ID", "")
GMAIL_CLIENT_SECRET = env("GMAIL_CLIENT_SECRET", "")
OUTLOOK_CLIENT_ID = env("OUTLOOK_CLIENT_ID", "")
OUTLOOK_CLIENT_SECRET = env("OUTLOOK_CLIENT_SECRET", "")
MAIL_COLLECTION_INTERVAL_MINUTES = int(env("MAIL_COLLECTION_INTERVAL_MINUTES", "") or 15)

# --- Bills, obligations and reminders (F08): channel providers. Credentials are deployment
# configuration, never stored in the database. Development uses MailHog and a fake Telegram.
# SMTP by default. For a provider's own API set EMAIL_BACKEND to one of Anymail's, for example
# anymail.backends.amazon_ses.EmailBackend, with its ANYMAIL_* settings.
EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")
globals().update({k: v for k, v in os.environ.items() if k.startswith("ANYMAIL_")})
EMAIL_HOST = env("EMAIL_HOST", "localhost")
EMAIL_PORT = int(env("EMAIL_PORT", "") or 1025)
EMAIL_FROM = env("EMAIL_FROM", "reminders@truestead.invalid")
# Sign-in and sign-up mail uses the same sender, so any SMTP provider works for both.
DEFAULT_FROM_EMAIL = EMAIL_FROM
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", False)
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_BOT_NAME = env("TELEGRAM_BOT_NAME", "")
VAPID_PRIVATE_KEY = env("VAPID_PRIVATE_KEY", "")
VAPID_PUBLIC_KEY = env("VAPID_PUBLIC_KEY", "")

# Crash reports, off unless SENTRY_DSN is set. Sentry or a self-hosted GlitchTip both accept them.
start_error_tracking(env("SENTRY_DSN", ""), env("SENTRY_ENVIRONMENT", "production"))
