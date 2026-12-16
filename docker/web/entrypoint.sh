#!/bin/sh

set -eu

# Wait until PostgreSQL accepts connections.
python - <<'PY'
import os
import time

import psycopg

MAX_ATTEMPTS = 30
RETRY_DELAY = 2
CONNECT_TIMEOUT = 2

for attempt in range(1, MAX_ATTEMPTS + 1):
    try:
        with psycopg.connect(
            dbname=os.environ["POSTGRES_DB"],
            user=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"],
            host=os.environ["POSTGRES_HOST"],
            port=os.environ["POSTGRES_PORT"],
            connect_timeout=CONNECT_TIMEOUT,
        ):
            break
    except psycopg.OperationalError as exc:
        if attempt == MAX_ATTEMPTS:
            raise SystemExit(
                f"PostgreSQL connection failed after {attempt} attempts: {exc}"
            )

        print(
            f"Waiting for PostgreSQL (attempt {attempt}/{MAX_ATTEMPTS}): {exc}",
            flush=True,
        )
        time.sleep(RETRY_DELAY)
PY

# Prepare the database and static files before starting Gunicorn.
python manage.py migrate --noinput
python manage.py seed
python manage.py collectstatic --noinput

exec "$@"
