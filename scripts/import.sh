#!/bin/sh
# Export the WordPress dump, then import users into the auth service and content into the main app.
# Both databases must already be migrated. Safe to run again: every step skips existing ids.
set -eu
cd "$(dirname "$0")/.."

docker compose --profile import run --rm wp_export || { docker compose --profile import down wp_source; exit 1; }
docker compose --profile import down wp_source
docker compose run --rm auth_service python manage.py import_wordpress_users
docker compose run --rm main_app python manage.py import_wordpress_content
