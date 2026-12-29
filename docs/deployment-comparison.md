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
| Background jobs | Celery, beat, Flower (optional) | Celery and beat |
| File storage | S3, Google, Azure or local | S3-compatible, encrypted by the app |
| Mail | Anymail (many providers) | SMTP, now with login and TLS |
| Error tracking | Sentry (optional) | none |
| Database backups | scripts in the Compose setup | encrypted backup job, needs configuring |
| Developer checks | pre-commit, Dependabot | ruff, mypy, import rules in CI |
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

## Worth adding next

| Priority | Item | Why |
|---|---|---|
| 1 | Make CI run again (PR 85) | tests do not run on pull requests today |
| 1 | Run the API and worker containers as a non-root user | limits what a break-in can do |
| 1 | `deploy.sh backup` and `restore`, rehearsed | backups are manual today |
| 2 | Put the worker under the restricted database role too | some jobs still need the owner's role |
| 2 | Dependabot and pre-commit | cheap, catches problems early |
| 2 | HSTS once the domain is settled | browsers then refuse plain HTTP |
| 2 | Error tracking (for example self-hosted GlitchTip) | must be set up to send no household data |
| 3 | Kubernetes manifests or a Helm chart | only if the deployment team uses Kubernetes |
| 3 | Azure Blob adapter | only if Azure-managed storage is required |
| 3 | Smaller multi-stage API image | faster downloads |

## Not recommended now

- **Django 6**: 5.2 is the long-term-support release.
- **Custom user model**: changing it with data already stored is risky and nothing needs it.
- **Splitting the settings file**: every difference between machines is already an environment variable.

## Known issue outside this change

The root `docker-compose.yml` (local development) still names `minio/minio`, which could not be
pulled from Docker Hub on 30 December 2026. `dev.cmd` does not use it.
