#!/usr/bin/env bash

set -euo pipefail

python /app/docker/web/prepare.py

exec "$@"
