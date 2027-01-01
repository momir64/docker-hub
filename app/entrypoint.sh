#!/bin/sh
set -eu

if [ "${1:-}" = "gunicorn" ]; then
    python manage.py wait_for_db
    python manage.py migrate --noinput
    python manage.py collectstatic --noinput --clear
    python manage.py generate_registry_keys
    python manage.py setup_super_admin
fi

exec "$@"
