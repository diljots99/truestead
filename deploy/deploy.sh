#!/bin/sh
# Usage:  ./deploy.sh [domain]           install or upgrade
#         ./deploy.sh user <email>       create a household owner; prints the password once
#         ./deploy.sh backup [folder]    database, documents and keys (stops the app briefly)
#         ./deploy.sh restore <folder>   replace everything here with a backup
#         ./deploy.sh status | logs | stop
set -eu
caller=$PWD
cd "$(dirname "$0")"

fail() { echo "$*" >&2; exit 1; }
random() { head -c 32 /dev/urandom | base64 | tr '+/' '-_' | tr -d '=\n'; }
env_file=.env
set_value() { sed -i "s|^$1=.*|$1=$2|" "$env_file"; }
value() { grep "^$1=" "$2" | head -n 1 | cut -d= -f2-; }
# A folder named on the command line is relative to where the command was typed.
from_caller() { case $1 in /*) echo "$1" ;; *) echo "$caller/$1" ;; esac; }
everything="proxy web api worker postgres redis storage clamav"
start() { docker compose up -d --wait --wait-timeout 600 $everything; }
# Fetch the published images; build them here if there are none to fetch.
images() { docker compose pull || docker compose build; }
sql() { docker compose exec -T postgres psql -q -U truestead -d postgres -v ON_ERROR_STOP=1 -c "$1"; }

# With a managed database or storage elsewhere, a copy of the bundled ones would be empty.
bundled_only() {
  if ! grep -q '^DATABASE_URL=[^@]*@postgres:5432/truestead' "$1" ||
     ! grep -q '^STORAGE_BACKEND=s3$' "$1" ||
     ! grep -q '^S3_ENDPOINT_URL=http://storage:8333$' "$1"; then
    fail "Backup and restore cover the bundled database and storage only. $1 points elsewhere: use your provider's backups."
  fi
}

backup() {
  [ -f .env ] || fail "Nothing is installed here yet."
  bundled_only .env
  umask 077
  if [ -n "${1:-}" ]; then dir=$(from_caller "$1"); else dir=$PWD/backups/$(date +%Y%m%d-%H%M%S); fi
  mkdir -p "$dir"
  docker compose up -d --wait postgres
  # Nothing may write while the database and the files are copied, so they match each other.
  running=$(docker compose ps --status running --services | grep -E '^(api|worker|storage)$' || true)
  # Wait until they are healthy again, so the app answers as soon as this command returns.
  trap '[ -z "$running" ] || docker compose up -d --wait --no-deps --no-recreate $running >/dev/null' EXIT
  docker compose stop api worker storage
  # A file gets its real name only once it is complete.
  docker compose exec -T postgres pg_dump -U truestead -Fc truestead > "$dir/database.dump.partial"
  docker compose run --rm -T --no-deps --entrypoint tar storage -C /data -cf - . > "$dir/documents.tar.partial"
  mv "$dir/database.dump.partial" "$dir/database.dump"
  mv "$dir/documents.tar.partial" "$dir/documents.tar"
  cp .env "$dir/env"
  echo "Backed up to $dir. It contains the keys: store it encrypted and away from this server."
}

restore() {
  [ -n "${1:-}" ] || fail "Usage: ./deploy.sh restore <folder>"
  dir=$(from_caller "$1")
  for f in database.dump documents.tar env; do
    [ -s "$dir/$f" ] || fail "$dir/$f is missing or empty."
  done
  if [ -f .env ]; then bundled_only .env; else bundled_only "$dir/env"; fi
  if [ "${2:-}" != --yes ]; then
    printf 'This replaces ALL data on this server with the backup in %s.\nType restore to go on: ' "$dir"
    read -r answer
    [ "$answer" = restore ] || fail "Nothing changed."
  fi
  [ -f .env ] || (umask 077 && cp "$dir/env" .env)
  images
  docker compose up -d --wait postgres

  # Prove the whole backup can be read before anything here is replaced.
  docker compose run --rm -T --no-deps --entrypoint tar storage -tf - < "$dir/documents.tar" > /dev/null
  sql "DROP DATABASE IF EXISTS truestead_restore WITH (FORCE)"
  sql "CREATE DATABASE truestead_restore"
  sql "DO \$\$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pfm_app') THEN CREATE ROLE pfm_app NOLOGIN; END IF; END \$\$"
  docker compose exec -T postgres pg_restore -U truestead -d truestead_restore --exit-on-error < "$dir/database.dump"

  docker compose stop proxy web api worker storage
  docker compose run --rm -T --no-deps --entrypoint sh storage \
    -c 'find /data -mindepth 1 -delete && tar -C /data -xf -' < "$dir/documents.tar"
  sql "DROP DATABASE IF EXISTS truestead WITH (FORCE)"
  sql "ALTER DATABASE truestead_restore RENAME TO truestead"
  # Keep this server's address and passwords; the data needs the keys it was written with.
  (umask 077 && cp .env .env.before-restore)
  for name in DJANGO_SECRET_KEY DOCUMENT_MASTER_KEY DOCUMENT_SEARCH_KEY; do
    key=$(value "$name" "$dir/env")
    [ -z "$key" ] || set_value "$name" "$key"
  done
  start
  echo "Restored from $dir."
}

make_env() {
  [ -f .env ] && return
  umask 077
  # Filled in under another name, so an interrupted run leaves no placeholder secrets behind.
  env_file=.env.new
  cp env.example "$env_file"
  password=$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')
  set_value DJANGO_SECRET_KEY "$(random)"
  set_value DOCUMENT_MASTER_KEY "$(random)"
  set_value DOCUMENT_SEARCH_KEY "$(random)"
  set_value POSTGRES_PASSWORD "$password"
  set_value S3_SECRET_ACCESS_KEY "$(random)"
  set_value FLOWER_PASSWORD "$(random)"
  set_value DATABASE_URL "postgresql://truestead:$password@postgres:5432/truestead"
  mv "$env_file" .env
  env_file=.env
  echo "Wrote deploy/.env with new secrets. Back it up somewhere safe."
}

case "${1:-up}" in
  user)
    [ -n "${2:-}" ] || { echo "Usage: ./deploy.sh user <email>" >&2; exit 2; }
    docker compose exec -T -e DB_RUNTIME_ROLE= api sh -c \
      'python manage.py create_household --email "$1" > /dev/null && cat /tmp/.env.local-users && rm /tmp/.env.local-users' sh "$2"
    ;;
  backup) backup "${2:-}" ;;
  restore) restore "${2:-}" "${3:-}" ;;
  status) docker compose ps ;;
  logs) docker compose logs -f --tail=100 ;;
  stop) docker compose down ;;
  *)
    domain=${1:-up}
    # Anything else typed here is a mistake, not a domain: do not rewrite a working server.
    case $domain in
      up | localhost) ;;
      -* | .* | *. | *[!A-Za-z0-9.-]*) fail "Unknown command or domain: $domain" ;;
      *.*) ;;
      *) fail "Unknown command or domain: $domain" ;;
    esac
    make_env
    if [ "$domain" != up ]; then
      set_value SITE_ADDRESS "$domain"
      set_value DJANGO_ALLOWED_HOSTS "$domain,api,127.0.0.1"
      set_value CSRF_TRUSTED_ORIGINS "https://$domain"
    fi
    images
    start
    # A changed Caddyfile is only read by a new container.
    docker compose up -d --wait --no-deps --force-recreate proxy
    echo "Running at https://$(value SITE_ADDRESS .env)"
    ;;
esac
