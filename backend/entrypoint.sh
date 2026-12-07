#!/usr/bin/env sh
set -eu

echo "Running Alembic database migrations..."
alembic upgrade head

echo "Starting CloudPulse backend..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
