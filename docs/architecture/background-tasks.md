# Background Tasks, Redis and Async Views

[Docs home](../README.md) · [Architecture Overview](overview.md)

Budgie runs slow or scheduled work outside the request: CSV exports, monthly
summary emails and nightly cleanup. Redis holds the cache, sessions and task
queue; a Celery worker runs the tasks and Celery beat schedules them. Django is
served over ASGI, and two async views handle requests that mostly wait.

## Redis

One password-protected Redis server runs on the internal `app` network. Each
use has its own logical database:

| DB | Used for |
| --- | --- |
| `0` | Django cache: sessions, DRF throttle counts, summary idempotency keys |
| `1` | Celery broker (the `celery` and `exports` queues) |
| `2` | Celery result backend, kept for one day |
| `3` | Test runs only, so tests never flush the development cache |

`docker/redis/redis.conf` explains each setting:

- **`appendonly yes`**: queued tasks and cached sessions survive a restart.
- **`maxmemory-policy noeviction`**: Celery requires a broker that never drops
  keys. Every cache key has a timeout, so memory stays bounded.
- **`protected-mode yes`** and a password from `REDIS_PASSWORD`.

Sessions use Django's `cached_db` engine: reads come from Redis, writes go to
Redis and PostgreSQL. Flushing or losing Redis logs nobody out. Redis is still
a hard dependency, however: Django's Redis cache does not hide connection
errors, so while Redis is down every page that reads the session returns 500.
`/health/` never reads the session, so it keeps answering and names the cause.

## Services

| Service | Image | Command | Health check |
| --- | --- | --- | --- |
| `redis` | `budgie/redis` | `redis-server` with config, password and memory limit | `redis-cli ping` |
| `web` | `budgie/web` | Gunicorn with Uvicorn workers; migrates first | `GET /` |
| `worker` | `budgie/web` | `celery worker` on the `celery` and `exports` queues | `celery inspect ping` |
| `beat` | `budgie/web` | `celery beat`, exactly one | none |

`worker` and `beat` reuse the web image with a different command. Only `web`
runs migrations and `collectstatic` (`PREPARE_ON_START`), and the Celery
services start after `web` is healthy, so the schema is always current. In
development, the worker restarts when a Python file in `apps/` or `config/`
changes, like Gunicorn's reload. In production, the worker also joins the
`edge` network to reach Resend SMTP.

```text
Browser → nginx → Gunicorn (Uvicorn workers) → Django → PostgreSQL
                                                  ↓ ↑
                                                Redis ← worker → PostgreSQL
                                                  ↑        ↓
                                                 beat    private volume → nginx
```

Run exactly one `beat`, or every scheduled task runs twice. Its schedule file
lives in `/tmp` and is rebuilt on start.

## Tasks

Tasks receive IDs and primitives, never model instances. Messages are JSON
only. Tasks are acknowledged after they finish (`acks_late`), so a task that
crashes the worker runs again, and every task is idempotent. Each task has a
soft limit of 240 seconds and a hard limit of 300.

| Task | App | Trigger | Queue | Retries | Idempotent because |
| --- | --- | --- | --- | --- | --- |
| `ping` | `common` | by hand | `celery` | none | no side effects |
| `export_transactions` | `reports` | export request | `exports` | 3 on database errors | conditional status update |
| `clear_expired_sessions` | `common` | beat, 03:30 | `celery` | none | `clearsessions` |
| `delete_expired_exports` | `reports` | beat, 03:40 | `celery` | none | deletes only what is expired |
| `delete_orphaned_avatars` | `accounts` | beat, 03:50 | `celery` | none | deletes only unreferenced files older than a day |
| `send_monthly_summaries` | `reports` | beat, 1st at 07:00; command | `celery` | none | fan-out only |
| `send_monthly_summary` | `reports` | fan-out | `celery` | 3 on SMTP errors | cache idempotency key |

The beat schedule is code: `CELERY_BEAT_SCHEDULE` in `config/settings.py`, in
the `TIMEZONE` from `.env`. Run any task now through the worker:

```bash
./forge.sh celery call apps.reports.tasks.delete_expired_exports
./forge.sh manage send_monthly_summaries --year 2026 --month 11
```

`send_monthly_summaries` selects active users with
`transactions.view_transaction` who have not turned off the summary on their
profile, then queues one email per user, so one failing address never blocks
the rest. Users without transactions that month get nothing. Before sending,
the task adds `summary:<user>:<year>-<month>` to the cache; if the key exists,
it sends nothing, and if sending fails it removes the key so a retry can send.

## Exports

```mermaid
sequenceDiagram
    participant Browser
    participant Web as web (Django)
    participant DB as PostgreSQL
    participant Redis
    participant Worker
    Browser->>Web: POST /reports/exports/new/ (filters)
    Web->>DB: INSERT export (pending)
    Web-->>Redis: on_commit: enqueue export_transactions
    Web-->>Browser: 302 to the status page
    Browser->>Web: GET status/?wait=20 (long poll)
    Worker->>Redis: take the task
    Worker->>DB: running, read transactions, ready
    Web-->>Browser: {"status": "ready", "download_url": ...}
    Browser->>Web: GET download/
    Web-->>Browser: X-Accel-Redirect (nginx sends the file)
```

- `request_export()` in `apps/reports/services.py` checks the limit of three
  pending or running exports per user, creates the `Export` row with a task ID
  generated up front, and enqueues the task with `transaction.on_commit`. The
  HTML view and the API both call it.
- The task applies the filters through `TransactionFilterForm`, the same form
  as the list page, so another user's tag in the stored filters is dropped
  rather than exported. It writes the CSV in chunks, saves it as `<id>.csv`
  and marks the export `ready` for seven days, or `failed` with a short
  message; tracebacks stay in the worker logs.
- The CSV writer prefixes `'` to text that starts with `=`, `+`, `-`, `@`, a
  tab or a carriage return, so spreadsheets do not run it as a formula.
- Files live in the `private` volume at `/app/private/exports/`, never under
  `/media/`. The storage refuses to build a URL for them.
- A download checks the owner and the `ready` status, then answers with an
  empty response and `X-Accel-Redirect: /protected/exports/<id>.csv`. nginx
  serves that path from an `internal` location, which returns 404 to direct
  requests.
- The database tracks the status, not the result backend: an export survives a
  Redis flush, and views read only the `Export` row.

## Async Views

Gunicorn manages the processes; each runs Uvicorn's event loop
(`config/workers.py`). Every existing sync view keeps working: under ASGI,
Django runs each sync request in its own thread.

Write an async view only when the request mostly waits on the network. Budgie
has two:

| View | Why it is async |
| --- | --- |
| `GET /health/` | Checks PostgreSQL, Redis and the worker at the same time; each check has a 2-second timeout |
| `GET /reports/exports/<id>/status/?wait=` | Long polling: a waiting request holds no thread, so many open polls cost almost nothing |

Async views return JSON, never full pages: `base.html` reads permissions, the
session and messages, which load data synchronously. Use the async ORM
(`aget`, `aupdate`, `aget_object_or_404`), `request.auser()` and
`user.ahas_perm()`.

`/health/` returns `{"status": "ok" | "degraded", "checks": {...},
"duration_ms": ...}` with 200 or 503. It names only `ok` or `error` per check,
never hosts, versions or error text. nginx's `/healthz` remains the container
liveness check, so a stopped worker never restarts `web`.

The status endpoint clamps `wait` to 0-25 seconds, below Gunicorn's and nginx's
timeouts, and returns the connection to the pool between polls. The export
page's `static/js/export_status.js` polls it with `wait=20` and reloads when the
status changes. Without JavaScript, a `<meta http-equiv="refresh">` inside
`<noscript>` reloads the page every 3 seconds.

## Database Connections

Under ASGI, persistent connections are not reused reliably, so `web` sets
`DJANGO_DB_POOL=true` and uses psycopg's pool: up to four connections per
Uvicorn worker. `worker` and `beat` keep `CONN_MAX_AGE=60`, because a pool's
background threads do not survive the prefork pool's `fork()`.

## Adding a Task

1. Write a `@shared_task` in the app's `tasks.py`. Pass IDs, not instances.
2. Make it idempotent: a second run must change nothing. Use a conditional
   `update()`, a status check or a cache key.
3. Retry only errors that a retry can fix, with `autoretry_for`, backoff and
   `max_retries`.
4. Enqueue from views with `transaction.on_commit`, so the worker never looks
   for a row that is not committed yet.
5. For a scheduled task, add an entry to `CELERY_BEAT_SCHEDULE` and a test for
   it.

## Testing

`config.test_runner.BudgieTestRunner` points the cache at Redis DB 3 and
Celery at an in-memory broker, so a forgotten `.delay()` never reaches the
development worker.

- Call task functions directly; they run in the test process.
- In view tests, patch the task's `apply_async` or `delay` and run commit hooks
  with `captureOnCommitCallbacks(execute=True)`.
- Test async views with `self.async_client` and `async def` test methods.
- Patch `asyncio.sleep` or the view's clock instead of waiting in tests.
- Do not use `task_always_eager`; it hides serialization bugs.
