# Truestead and cookiecutter-django

Compared on 30 December 2026 with [cookiecutter-django](https://github.com/cookiecutter/cookiecutter-django),
a generator for new Django projects. It is a source of ideas, not something to migrate onto.

## Side by side

| Area | cookiecutter-django | Truestead |
|---|---|---|
| Django and Python | Django 6.0, Python 3.14 | Django 5.2 (LTS), Python 3.13 |
| Settings | environment variables; separate base, local, production files | environment variables; one file |
| Users | custom user model | Django's own user |
| Sign-in | django-allauth; sign-up can be switched off | django-allauth with passkeys and MFA; sign-up switch added |
| API | DRF or Ninja, optional | DRF with OpenAPI, separate Next.js app |
| Server | Gunicorn, or Gunicorn with Uvicorn workers | Uvicorn |
| Production stack | Compose with Traefik and Let's Encrypt | Compose with Caddy (added) |
| Background jobs | Celery, beat, Flower (optional) | Celery, beat, Flower (optional, added) |
| File storage | S3, Google, Azure or local | S3-compatible or Azure Blob, encrypted by the app |
| Mail | Anymail (many providers) | SMTP or Anymail (added) |
| Error tracking | Sentry (optional) | Sentry or GlitchTip, with household data removed (added) |
| Backups | database scripts | `deploy.sh backup` and `restore` for database, files and keys (added) |
| Developer checks | pre-commit, Dependabot | ruff, mypy, import rules; pre-commit and Dependabot (added) |
| Other hosts | Heroku, PythonAnywhere | not targeted |

Where Truestead goes further: row-level security per household, an append-only ledger and audit
trail, encrypted documents and account numbers, and a virus scan on upload.

## Added with this change

- One-command production stack with automatic HTTPS, and a test that installs it in CI.
- `/healthz` and `/readyz`.
- The API runs under the restricted `pfm_app` database role. Before, nothing switched to it outside
  tests, so row-level security depended on which database user `DATABASE_URL` named.
- Sign-up can be closed (closed in the production stack).
- SMTP login and TLS, S3 region and machine-role credentials, database SSL options, proxy HTTPS.
- Non-root containers, and a two-stage API image.
- Backup and restore, including onto an empty server.
- Error tracking, Dependabot, pre-commit, Flower, HSTS, Anymail and Azure Blob Storage.

## Still open

| Priority | Item | Why |
|---|---|---|
| 1 | Make CI run again (PR 85) | tests do not run on pull requests today |
| 2 | Put the worker under the restricted database role too | some jobs still need the owner's role |
| 3 | Kubernetes manifests or a Helm chart | only if the deployment team uses Kubernetes |
| 3 | Google Cloud Storage adapter | only if its S3-compatible mode is not enough |

## Not recommended now

- **Django 6**: 5.2 is the long-term-support release.
- **Custom user model**: changing it with data already stored is risky and nothing needs it.
- **Splitting the settings file**: every difference between machines is already an environment variable.

## Also changed

The root `docker-compose.yml` (local development) used MinIO images that can no longer be pulled and
the unmaintained MailHog; it now uses SeaweedFS and Mailpit.
