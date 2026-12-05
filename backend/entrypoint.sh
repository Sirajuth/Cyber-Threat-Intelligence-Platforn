#!/bin/sh
# Backend entrypoint: run migrations then start the application.
set -e

echo "Running database migrations..."
alembic upgrade head

echo "Starting application..."
exec "$@"
