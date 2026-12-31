# Deploying Truestead

One server, one command. It needs Linux with Docker and Docker Compose. Plan for about 8 GB of
memory (the virus scanner alone takes around 3 GB) and open ports 80 and 443.

```sh
git clone https://github.com/diljots99/truestead.git
cd truestead/deploy
./deploy.sh money.example.org        # your domain, already pointing at this server
./deploy.sh user you@example.org     # creates the first owner and prints the password once
```

To try it on your own machine, run `./deploy.sh` with no domain and open https://localhost (the
browser warns about the local certificate).

| Task | Command |
|---|---|
| Upgrade | `./deploy.sh backup`, then `git pull && ./deploy.sh` |
| State, logs, stop | `./deploy.sh status`, `./deploy.sh logs`, `./deploy.sh stop` |
| Settings | edit `deploy/.env`, then `./deploy.sh` |

**A server installed before the beta** runs PostgreSQL 17, and PostgreSQL 19 cannot open its data.
Before pulling: `./deploy.sh backup`. Then `docker compose down`, `docker volume rm truestead_pgdata`,
`git pull`, `./deploy.sh` and `./deploy.sh restore backups/<that folder>`.

## What runs

| Service | Image | Purpose |
|---|---|---|
| proxy | Caddy | HTTPS with automatic certificates |
| web | truestead-web | the app's pages |
| api | truestead-api | the API, over ASGI, under the restricted database role |
| worker | truestead-api | background jobs and the schedule. **Run exactly one.** |
| setup | truestead-api | migrations and the document bucket, then exits |
| postgres, redis | official images | data, queue and cache |
| storage | SeaweedFS | S3-compatible document storage |
| clamav | ClamAV | scans uploads; uploads are refused without it |

Only the proxy is published. The script builds the images itself if it cannot download them.

## Back up and restore

```sh
./deploy.sh backup                      # into backups/<date and time>/
./deploy.sh restore backups/20270101-020000
```

A backup holds the database, the documents and **`.env`, with the keys that unlock them**. Store it
encrypted and away from the server. The app is stopped while it copies, so schedule it for a quiet
hour, for example with cron: `0 2 * * * cd /opt/truestead/deploy && ./deploy.sh backup`.
Old folders are not removed for you.

Restoring **replaces everything** on the server, after asking you to type `restore`. It loads the
backup into a new database first, so a damaged one stops before anything is replaced. On a new server,
clone the repository, copy the backup there and run `restore`. Both are tested on every change.

This covers the bundled database and storage. With managed services, use the provider's backups.

## Email

Reminders and password messages need a mail provider. For SMTP set `EMAIL_HOST`, `EMAIL_PORT`,
`EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS=1` and `EMAIL_FROM`. For a provider's own
API, set `EMAIL_BACKEND` to an [Anymail](https://anymail.dev) backend and its `ANYMAIL_*` settings.

## Watching it

- **Crash reports**: set `SENTRY_DSN` to a Sentry or self-hosted GlitchTip project. Request bodies,
  headers, addresses, variables and error text are removed first. Off by default.
- **Jobs**: `docker compose --profile monitor up -d` starts Flower on the server's port 5555, user
  `admin`, password `FLOWER_PASSWORD` in `.env`. Reach it with `ssh -L 5555:localhost:5555 server`.
- **HTTPS only**: once your domain works, set `HSTS_SECONDS=31536000` and run `./deploy.sh`.

## Cloud providers

**The tested route is a plain Linux virtual machine**, so it is the same everywhere: EC2 (AWS),
Compute Engine (GCP), a Virtual Machine (Azure), or your own hardware.

Using a provider's managed services instead has **not been tested**. The settings exist:

| Need | Setting | AWS | GCP | Azure |
|---|---|---|---|---|
| PostgreSQL 16+ | `DATABASE_URL=...?sslmode=require` | RDS | Cloud SQL | Database for PostgreSQL |
| Redis | `CELERY_BROKER_URL`, `CACHE_URL` | ElastiCache | Memorystore | Azure Cache |
| Documents | `S3_*` | S3 (leave endpoint and keys empty to use the machine's role; set `S3_REGION`) | Cloud Storage with HMAC keys | Blob Storage: `STORAGE_BACKEND=azure`, `AZURE_STORAGE_CONNECTION_STRING`, `AZURE_CONTAINER` |
| Mail | `EMAIL_*` | SES | any SMTP provider | any SMTP provider |

Check these before choosing managed PostgreSQL:

- **The database owner must have `BYPASSRLS`.** Sign-in looks up the household through functions
  that run with the owner's rights. Managed services often withhold this; without it nobody can
  get past sign-in. Confirm it first.
- The owner must be able to `SET ROLE pfm_app` (on PostgreSQL 16+: `GRANT pfm_app TO <owner>`).
- The `btree_gist` extension must be allowed (Azure lists allowed extensions in `azure.extensions`).

### Container platforms (ECS, AKS, GKE, Kubernetes)

Run the two images with these processes. No manifests are provided yet.

| Process | Command | Copies | Set as well |
|---|---|---|---|
| setup (before each release) | `sh -c "python manage.py migrate --noinput && python manage.py db_grants && python manage.py ensure_bucket"` | 1 | |
| api | image default | any | `DB_POOL=1`, `DB_RUNTIME_ROLE=pfm_app` |
| worker | `celery -A config worker -B -l info -Q celery,extraction -s /tmp/celerybeat-schedule` | exactly 1 | |
| web | image default | any | `API_BASE_URL` |

- Probes: `/healthz` (alive) and `/readyz` (database and cache reachable), on the API.
- The load balancer sends `/api/v1/*` and `/api/auth/*` to the API and everything else to web.
- The published web image expects the API at `http://api:8000`. For another address, rebuild it
  with `--build-arg API_BASE_URL=...`; that name must also be in `DJANGO_ALLOWED_HOSTS`.
- Set `FORWARDED_ALLOW_IPS` on the API to the load balancer's address range. Without it everyone
  shares one sign-in rate limit.
- Set `TRUST_PROXY_HEADERS=1` only when the load balancer sets `X-Forwarded-Proto` itself.
