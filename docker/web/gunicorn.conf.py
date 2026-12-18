import math
import os

# Server
bind = "0.0.0.0:8000"
timeout = 30
graceful_timeout = 30

# Workers: Gunicorn manages the processes, each runs Uvicorn's event loop.
worker_class = "config.workers.BudgieUvicornWorker"
workers = int(
    os.environ.get("GUNICORN_WORKERS")
    or 2 * math.ceil(float(os.environ["WEB_CPUS"])) + 1
)
max_requests = 1000
max_requests_jitter = 100

# Logging
accesslog = "-"
errorlog = "-"
loglevel = os.environ["GUNICORN_LOG_LEVEL"]

# Development
reload = os.environ["GUNICORN_RELOAD"].lower() in {"true", "1", "yes"}
