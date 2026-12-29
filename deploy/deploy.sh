#!/bin/sh
# Usage:  ./deploy.sh [domain]           install or upgrade
#         ./deploy.sh user <email>       create a household owner; prints the password once
#         ./deploy.sh backup [folder]    database, documents and keys (stops the app briefly)
#         ./deploy.sh restore <folder>   replace everything here with a backup
#         ./deploy.sh status | logs | stop
set -eu
cd "$(dirname "$0")"

random() { head -c 32 /dev/urandom | base64 | tr '+/' '-_' | tr -d '=\n'; }
set_value() { sed -i "s|^$1=.*|$1=$2|" .env; }

value() { grep "^$1=" "$2" | head -n 1 | cut -d= -f2-; }
everything="proxy web api worker postgres redis storage clamav"
start() { docker compose up -d --wait --wait-timeout 600 $everything; }

backup() {
  umask 077
  dir=${1:-backups/$(date +%Y%m%d-%H%M%S)}
  mkdir -p "$dir"
  # Nothing may write while the database and the files are copied, so they match each other.
  trap 'docker compose start storage api worker >/dev/null' EXIT
  docker compose stop api worker storage
  docker compose exec -T postgres pg_dump -U truestead -Fc truestead > "$dir/database.dump"
  docker compose run --rm -T --no-deps --entrypoint tar storage -C /data -cf - . > "$dir/documents.tar"
  cp .env "$dir/env"
  echo "Backed up to $dir. It contains the keys: store it encrypted and away from this server."
}

restore() {
  dir=${1:?Usage: ./deploy.sh restore <folder>}
  for f in database.dump documents.tar env; do
    [ -s "$dir/$f" ] || { echo "$dir/$f is missing or empty." >&2; exit 1; }
  done
  if [ "${2:-}" != --yes ]; then
    printf 'This replaces ALL data on this server with the backup in %s.\nType restore to go on: ' "$dir"
    read -r answer
    [ "$answer" = restore ] || { echo "Nothing changed."; exit 1; }
  fi
  if [ -f .env ]; then
    # Keep this server's address and passwords; the data needs the keys it was written with.
    for name in DJANGO_SECRET_KEY DOCUMENT_MASTER_KEY DOCUMENT_SEARCH_KEY; do
      set_value "$name" "$(value "$name" "$dir/env")"
    done
  else
    (umask 077 && cp "$dir/env" .env)
  fi
  docker compose stop proxy web api worker storage
  docker compose up -d --wait postgres
  sql() { docker compose exec -T postgres psql -q -U truestead -d postgres -v ON_ERROR_STOP=1 -c "$1"; }
  sql "DROP DATABASE IF EXISTS truestead WITH (FORCE)"
  sql "CREATE DATABASE truestead"
  sql "DO \$\$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pfm_app') THEN CREATE ROLE pfm_app NOLOGIN; END IF; END \$\$"
  docker compose exec -T postgres pg_restore -U truestead -d truestead --exit-on-error < "$dir/database.dump"
  docker compose run --rm -T --no-deps --entrypoint sh storage \
    -c 'find /data -mindepth 1 -delete && tar -C /data -xf -' < "$dir/documents.tar"
  start
  echo "Restored from $dir."
}

make_env() {
  [ -f .env ] && return
  umask 077
  cp env.example .env
  password=$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')
  set_value DJANGO_SECRET_KEY "$(random)"
  set_value DOCUMENT_MASTER_KEY "$(random)"
  set_value DOCUMENT_SEARCH_KEY "$(random)"
  set_value POSTGRES_PASSWORD "$password"
  set_value S3_SECRET_ACCESS_KEY "$(random)"
  set_value FLOWER_PASSWORD "$(random)"
  set_value DATABASE_URL "postgresql://truestead:$password@postgres:5432/truestead"
  echo "Wrote deploy/.env with new secrets. Back it up somewhere safe."
}

case "${1:-up}" in
  user)
    [ -n "${2:-}" ] || { echo "Usage: ./deploy.sh user <email>" >&2; exit 2; }
    docker compose exec -T -e DB_RUNTIME_ROLE= -e OWNER_PASSWORD_FILE=/tmp/owner api sh -c \
      'python manage.py create_household --email "$1" && cat /tmp/owner && rm /tmp/owner' sh "$2"
    ;;
  backup) backup "${2:-}" ;;
  restore) restore "${2:-}" "${3:-}" ;;
  status) docker compose ps ;;
  logs) docker compose logs -f --tail=100 ;;
  stop) docker compose down ;;
  *)
    make_env
    if [ "${1:-up}" != up ]; then
      set_value SITE_ADDRESS "$1"
      set_value DJANGO_ALLOWED_HOSTS "$1,api,127.0.0.1"
      set_value CSRF_TRUSTED_ORIGINS "https://$1"
    fi
    # Fetch the published images; build them here if there are none to fetch.
    docker compose pull || docker compose build
    start
    echo "Running at https://$(grep '^SITE_ADDRESS=' .env | cut -d= -f2)"
    ;;
esac
