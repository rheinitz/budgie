#!/usr/bin/env bash

set -euo pipefail

# Only web migrates and collects static files. The Celery services share the
# image but start after web is healthy, so the schema is already current.
if [[ "${PREPARE_ON_START:-false}" == "true" ]]; then
    python /app/docker/web/prepare.py
fi

exec "$@"
