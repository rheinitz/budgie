import math
import os

# Server
bind = "0.0.0.0:8000"
timeout = 30
graceful_timeout = 30

# Workers
workers = int(
    os.environ.get("GUNICORN_WORKERS")
    or 2 * math.ceil(float(os.environ["WEB_CPUS"])) + 1
)
threads = int(os.environ["GUNICORN_THREADS"])
max_requests = 1000
max_requests_jitter = 100

# Logging
accesslog = "-"
errorlog = "-"
loglevel = os.environ["GUNICORN_LOG_LEVEL"]

# Development
reload = os.environ["GUNICORN_RELOAD"].lower() in {"true", "1", "yes"}
