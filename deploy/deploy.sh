#!/bin/sh
# Usage:  ./deploy.sh [domain]           install or upgrade
#         ./deploy.sh user <email>       create a household owner; prints the password once
#         ./deploy.sh status | logs | stop
set -eu
cd "$(dirname "$0")"

random() { head -c 32 /dev/urandom | base64 | tr '+/' '-_' | tr -d '=\n'; }
set_value() { sed -i "s|^$1=.*|$1=$2|" .env; }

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
  set_value DATABASE_URL "postgresql://truestead:$password@postgres:5432/truestead"
  echo "Wrote deploy/.env with new secrets. Back it up somewhere safe."
}

case "${1:-up}" in
  user)
    [ -n "${2:-}" ] || { echo "Usage: ./deploy.sh user <email>" >&2; exit 2; }
    docker compose exec -T -e DB_RUNTIME_ROLE= api sh -c \
      'python manage.py create_household --email "$1" && cat /.env.local-users && rm /.env.local-users' sh "$2"
    ;;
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
    docker compose up -d --wait --wait-timeout 600 proxy web api worker postgres redis storage clamav
    echo "Running at https://$(grep '^SITE_ADDRESS=' .env | cut -d= -f2)"
    ;;
esac
