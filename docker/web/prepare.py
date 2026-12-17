import os
import subprocess
import sys
import time

import psycopg

MAX_ATTEMPTS = 30
RETRY_DELAY = 2
CONNECT_TIMEOUT = 2

connection = None
for attempt in range(1, MAX_ATTEMPTS + 1):
    try:
        connection = psycopg.connect(
            dbname=os.environ["POSTGRES_DB"],
            user=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"],
            host=os.environ["POSTGRES_HOST"],
            port=os.environ["POSTGRES_PORT"],
            connect_timeout=CONNECT_TIMEOUT,
            autocommit=True,
        )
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

if connection is None:
    raise SystemExit("PostgreSQL connection was not established")

# Only one web container should prepare the shared database and static volume.
with connection:
    connection.execute("SELECT pg_advisory_lock(1112884295, 2)")

    commands = [
        ["migrate", "--noinput"],
        ["seed"],
        ["collectstatic", "--noinput"],
    ]

    for command in commands:
        result = subprocess.run([sys.executable, "manage.py", *command])
        if result.returncode != 0:
            print(f"Startup command failed: {' '.join(command)}", file=sys.stderr)
            raise SystemExit(result.returncode)
