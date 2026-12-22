# Local development

How to run Truestead on your own machine as a human developer: database, backend, frontend, test
data, and the quality gates. Everything here is development-only; nothing uses real financial data.

## Quick start (no Docker)

Four terminals' worth of commands, copy-paste in order. You need only [uv](https://docs.astral.sh/uv/)
and Node.js 22+ with pnpm (`npm install -g pnpm` if you do not have it).

**Why not SQLite?** Truestead keeps the ledger honest inside the database itself: row-level security
between households, triggers that refuse unbalanced or edited entries, and an overlap constraint
for statements. That is PostgreSQL-only SQL, so SQLite cannot run it (the app stops at start-up
with a message saying so). The commands below start a real PostgreSQL for you without Docker.

**Terminal 1: the database.** Leave it running. It creates the `truestead` database and writes
the right `DATABASE_URL` into `backend/.env` each time it starts.

```powershell
Copy-Item .env.example backend/.env
Copy-Item frontend/.env.example frontend/.env.local
.\backend\tools\start-db.ps1
```

The first start downloads PostgreSQL (about 1 minute). Press Ctrl+C to stop it; your data stays in
`backend/.pgdata`.

**Terminal 2: the backend**, once the database says "PostgreSQL is running":

```powershell
cd backend
uv sync
uv run python manage.py migrate
uv run python manage.py db_grants
uv run python manage.py seed_dev_household
uv run python manage.py runserver
```

**Terminal 3: the frontend**

```powershell
cd frontend
pnpm install
pnpm dev
```

Open <http://localhost:3000>. Sign in as `owner@truestead.test`; the generated password is in
`.env.dev-users` at the repository root. Backend settings load from `backend/.env` automatically, so
no `--env-file` flag is needed.

`.env.example` is already set for this path: documents are kept in memory (lost on restart) and
background jobs run inline, so you need no Redis, MinIO or worker. The Docker route below is
optional.

To run the tests against this same database: `cd backend; uv run pytest`. `start-db.ps1` already
set `TEST_DATABASE_URL`; tests use their own `test_truestead` database on it, never your data.

## Your own data (a second database) and the Django admin

The quick start gives you a **sample** household. To try the app with **your own** data, use a
separate database so the sample stays untouched. Keep real statements and numbers on your machine
only: the database lives in `backend/.pgdata`, which is git-ignored, and nothing real may ever be
committed or put in `tests/` (see `CLAUDE.md`).

```powershell
cd backend
uv run python tools/create_database.py truestead_real   # prints the DATABASE_URL to use
```

Put that `DATABASE_URL=...` line in `backend/.env` (replace the existing one; keep the old line in a
comment to switch back), then restart the backend and run:

```powershell
uv run python manage.py migrate
uv run python manage.py db_grants
uv run python manage.py create_household --email you@example.com --household "Our home" --name "Your name" --admin
```

The command creates an empty household and one owner (no sample data). The password is written to
`.env.local-users` at the repository root (git-ignored), never printed. `--admin` also lets that user
sign in to the Django admin. Sign in at <http://localhost:3000> with that email.

**Django admin** (development only): open <http://localhost:3000/admin/> or the "Django admin
(development)" link at the bottom of the Settings group in the sidebar. It lists every model of every
app (households, users, memberships, people, the ledger and the rest), and a superuser sees rows
across all households. Everything the product guards (household data, the ledger, append-only and
shared reference tables) is view only; only users and e-mail addresses can be edited, and password
hashes, token hashes, ciphertext and other secrets never show. The cross-household read is a
development-only middleware (`pfm/common/dev_admin.py`) installed only when `DJANGO_DEBUG=1` and
the admin are both on; the API keeps row-level security as before. It is on when `DJANGO_DEBUG=1` and can be
set with `ENABLE_DJANGO_ADMIN=0|1`. Production builds do not show the link.

## Connection pooling

`DB_POOL=1` keeps database connections open and shares them between requests (`DB_POOL_MAX_SIZE`,
default 20). `dev.cmd` switches it on for the web server. Before a connection is reused the household
and role set on it are cleared (`backend/pfm/common/db_pool.py`); anything new that a request sets on
the session must be cleared there too. Leave it off for Celery's prefork workers.

## Profiling slow requests

Both switches need `DJANGO_DEBUG=1` and are off by default (names are in `.env.example`):

- `PROFILE_REQUESTS=1` logs every request slower than `PROFILE_SLOW_MS` (default 1000) as one line
  (method, route, status, ms, SQL query count and SQL ms) to `truestead-profile.log` in the system
  temp folder (`PROFILE_LOG` to move it). `PROFILE_CPROFILE=1` adds a function-level summary of each
  slow request. All of it is in `backend/pfm/common/profiling.py`.
- `ENABLE_DEBUG_TOOLBAR=1` adds django-debug-toolbar (a dev dependency); JSON calls are listed in its
  history panel at <http://localhost:8000/__debug__/>.

What was found with them is in [`docs/performance/slow-apis.md`](performance/slow-apis.md).

## One command for everything (Windows)

From the repository root, `dev.cmd` starts PostgreSQL, applies migrations and opens the backend
(8000) and frontend (3000) in their own windows. It uses the database `truestead_real` (created
if missing); `dev.cmd truestead` runs on the sample database instead.

`create-user.cmd you@example.com [database] ["Your name"]` creates a household owner who is also a
Django superuser, with a generated password written to `.env.local-users` (it replaces that file).

## Prerequisites

| Tool | Version | Used for |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) | recent | Python environment and commands for `backend/` |
| Python | 3.13 (uv installs it for you) | Django backend |
| Node.js + [pnpm](https://pnpm.io/) | Node 22 LTS or newer | Next.js frontend |
| Docker with Compose v2 | recent | PostgreSQL, Redis, MinIO (**optional**, see [no Docker](#running-without-docker)) |

## 1. Create the environment files

Two git-ignored files hold your local settings. Templates are committed next to them.

| File | Template | Read by |
|---|---|---|
| `backend/.env` | [`.env.example`](../.env.example) (repository root) | Django (loads it itself), Celery, Docker Compose |
| `frontend/.env.local` | [`frontend/.env.example`](../frontend/.env.example) | Next.js (loaded automatically) |

```powershell
Copy-Item .env.example backend/.env
Copy-Item frontend/.env.example frontend/.env.local
```

Then edit `backend/.env`:

- `DJANGO_SECRET_KEY`: any long random string.
- `POSTGRES_PASSWORD`: choose one, and use the same password inside `DATABASE_URL`.
- `S3_ACCESS_KEY_ID` / `S3_SECRET_ACCESS_KEY`: choose any values (MinIO needs a secret of 8+
  characters). They become the MinIO root login.
- `DOCUMENT_MASTER_KEY`: generate one with
  `python -c "import base64,secrets;print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"`.
  If you lose it, documents stored under it can no longer be decrypted. Empty is accepted while
  `DJANGO_DEBUG=1` (a key is derived from the secret key), but not otherwise.

`frontend/.env.local` normally needs no edit: `API_BASE_URL` points at the Django dev server on
`http://127.0.0.1:8000`.

> [!WARNING]
> Never commit either file, and never put real passwords, statements or account numbers in them. The
> repository's `.gitignore` already excludes `.env*` (except the `.env.example` templates).

## 2. Start the services

From the repository root:

```powershell
docker compose --env-file backend/.env up -d postgres redis minio
```

`--env-file backend/.env` makes Compose use the same passwords as the backend. This starts:

| Service | Port | Notes |
|---|---|---|
| PostgreSQL 17 | 5432 | database `truestead`, user `truestead` |
| Redis | 6379 | Celery broker |
| MinIO | 9000 (API), 9001 (console) | log in to the console at <http://localhost:9001> with the S3 keys from `backend/.env`; create a bucket named like `S3_BUCKET` (`truestead-documents`) |

## 3. Run the backend

Django reads `backend/.env` by itself, so plain `uv run` commands work (a real environment variable still wins over the file):

```powershell
cd backend
uv sync
uv run python manage.py migrate
uv run python manage.py db_grants
uv run python manage.py seed_dev_household
uv run python manage.py runserver
```

- `db_grants` gives the restricted `pfm_app` database role its limited rights (no delete on ledger
  tables). Run it after each `migrate`.
- `seed_dev_household` creates a sample household with an owner and a member, plus *HDFC Savings* and
  *ICICI Card* accounts. The generated passwords are written to `.env.dev-users` in the repository
  root (git-ignored) and are never printed.
- The API is at <http://localhost:8000/api/v1/>.

If you want a background worker (recurring items, scheduled jobs), run it in another terminal, or
set `CELERY_TASK_ALWAYS_EAGER=1` in `backend/.env` to run tasks inline instead:

```powershell
cd backend
uv run celery -A config worker -B -l info
```

## 4. Run the frontend

In a second terminal:

```powershell
cd frontend
pnpm install
pnpm generate:api
pnpm dev
```

Open <http://localhost:3000> and sign in as `owner@truestead.test` with the password from
`.env.dev-users`. The Next.js server proxies `/api/*` (the API and sign-in pages) to Django, so the browser
only ever talks to port 3000 and cookies stay same-site.

## Running without Docker

The [quick start](#quick-start-no-docker) is this path. In short: `backend/tools/start-db.ps1` runs a
throwaway local PostgreSQL (data in `backend/.pgdata`, git-ignored) and keeps `DATABASE_URL` in
`backend/.env` correct. To reset the local data, stop it and delete `backend/.pgdata`.

## Quality gates

All of these must pass before a pull request is merged.

```powershell
cd backend
uv run pytest --cov --cov-branch --cov-fail-under=100
uv run lint-imports
uv run ruff check
uv run mypy .
```

```powershell
cd frontend
pnpm lint
pnpm typecheck
pnpm test --coverage
```

Backend tests need PostgreSQL 16+. Set `TEST_DATABASE_URL` in `backend/.env` to use one you already
run (for example the `dev_postgres.py` server); leave it empty to have Testcontainers start
PostgreSQL 17 (needs Docker).

### End-to-end tests

Playwright reads its settings from your shell, not from `frontend/.env.local`. With both servers
running and the household seeded, copy the owner password from `.env.dev-users`:

```powershell
cd frontend
$env:E2E_OWNER_EMAIL = "owner@truestead.test"
$env:E2E_OWNER_PASSWORD = "<owner password from .env.dev-users>"
pnpm test:e2e
```

Without those two variables the end-to-end tests skip themselves.

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| `password authentication failed` from Django | `POSTGRES_PASSWORD` and the password in `DATABASE_URL` differ, or the `pgdata` volume was created with an older password. `docker compose down -v` resets it (this deletes local data). |
| `Missing required environment variable DATABASE_URL` | `backend/.env` is missing. `Copy-Item .env.example backend/.env`, then start the database. |
| `DATABASE_URL must be a PostgreSQL URL` | A `sqlite:` URL is in `backend/.env`. SQLite cannot run Truestead; run `start-db.ps1` to set a PostgreSQL URL. |
| `pnpm` is not recognized | pnpm is not installed. Run `npm install -g pnpm` (or `corepack enable`) and open a new terminal. To skip it, `npx next dev` starts the frontend if `frontend/node_modules` already exists. |
| `connection refused` to the database | `start-db.ps1` is not running (Terminal 1), or it was restarted on a new port: run Django again so it reads the new `.env`. |
| Sign-in works but pages show 502 or network errors | Django is not running on the address in `API_BASE_URL`. |
| Document upload fails | MinIO bucket missing (create it in the console), or switch to `STORAGE_BACKEND=memory`. |
| CSRF or cookie errors in the browser | Use <http://localhost:3000> (not `127.0.0.1`), matching `CSRF_TRUSTED_ORIGINS`. |
