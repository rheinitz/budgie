# Installation

[Docs home](../README.md) · Next: [User Guide](user-guide.md) · [Production Deployment](../deployment/production.md)

Budgie runs Django, PostgreSQL, Redis, a Celery worker and scheduler, and nginx in Docker containers. The supported workflow uses Bash on Linux, Git, Docker Engine and the Docker Compose plugin. Your user must be able to access the Docker daemon; `forge.sh` requires a non-root user to belong to the `docker` group. Membership in that group grants root-equivalent privileges.

Bootstrap and Google Fonts load from CDNs, so the browser needs internet access to display them.

## 1. Configure the Stack

```bash
git clone https://github.com/rheinitz/budgie.git
cd budgie
cp .env.local.example .env.local
```

For a local demo, the copied `.env.local` works without editing. It selects `dev` and contains example secrets.

The example secrets are public and insecure. Before using real data or deploying, replace `DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD` and `REDIS_PASSWORD` with separate, securely generated values. `forge.sh` refuses to start while any of them is missing or empty. If Python 3 is available on your host, `python3 -c 'import secrets; print(secrets.token_urlsafe(50))'` generates one; run it separately for each secret. Keep the values quoted: the file is sourced by Bash, so use values safe inside the chosen quotes.

`.env.local` is ignored by Git. Never commit or share it. If a database volume already exists, changing its password requires an additional database update, described below.

`forge.sh` loads configuration in this order:

1. `.env.local`: environment selection and secrets.
2. `.env`: shared, non-sensitive settings.
3. `env/dev/.env` or `env/prod/.env`: environment-specific settings.

The last file provides values such as host ports, allowed hosts, debug mode and resource limits. These files are Bash scripts, not automatically loaded by Django; only source files you trust. For development, nginx uses port `8080`, PostgreSQL host port `5432` and Redis host port `6379`, all on localhost only. If a port is in use, change `NGINX_HTTP_PORT`, `POSTGRES_HOST_PORT` or `REDIS_HOST_PORT` in `env/dev/.env` before starting.

## 2. Start Development

```bash
./forge.sh up --build --wait
./forge.sh ps
```

Open <http://127.0.0.1:8080/> or use the nginx port you configured. Startup waits for PostgreSQL and Redis, runs migrations and any SQL seeds, collects static files, and starts Gunicorn with Uvicorn workers. `worker` and `beat` start once `web` is healthy. The first run may take longer while images are built.

`./forge.sh ps` lists `postgres`, `redis`, `web`, `worker`, `beat`, `nginx` and,
in development, `mailpit`. All but `beat` have a health check.
<http://127.0.0.1:8080/health/> reports whether PostgreSQL, Redis and the worker
answer.

A new account receives starter types and tags but no transactions. See the [User Guide](user-guide.md) for a first walk through.

Development email, including password resets, is captured by Mailpit at
<http://127.0.0.1:8025/>. It is not sent to the recipient's inbox. Change
`MAILPIT_UI_PORT` in `env/dev/.env` if port 8025 is in use.

## Common Commands

Run these from the project root:

```bash
./forge.sh ps
./forge.sh logs web
./forge.sh manage check
./forge.sh manage makemigrations
./forge.sh manage migrate
./forge.sh manage test
./forge.sh manage createsuperuser
./forge.sh psql
./forge.sh redis ping
./forge.sh celery inspect ping
./forge.sh logs worker
./forge.sh logs beat
./forge.sh shell
```

`manage` runs a Django management command in the web container. `psql` opens the PostgreSQL prompt and `redis` runs `redis-cli` in the redis container, already authenticated. `celery` runs `celery -A config ...` in the worker container, for example `./forge.sh celery call apps.reports.tasks.delete_expired_exports` to run a task now. `shell` opens a shell in the web container. The Django admin is at `/admin/`.

In development, the worker restarts when a Python file in `apps/` or `config/`
changes. `beat` reads its schedule at start; restart it with
`./forge.sh restart beat` after changing `CELERY_BEAT_SCHEDULE`. See
[Background Tasks](../architecture/background-tasks.md) for every task.

To grant a staff role, log in to the admin as a superuser, open the user, enable
**Staff status**, and select **Support** or **Auditors** under **Groups**. Remove
the **Members** group if its budget-editing permissions are not intended:
permissions from multiple groups are combined. See the
[role matrix](../architecture/overview.md#roles-and-access) for what each role grants.

Use `./forge.sh stop` to stop containers without removing them and `./forge.sh start` to start them again. `./forge.sh down` removes the containers and networks but keeps named volumes; `./forge.sh up --wait` recreates the stack. Do not pass `--volumes` to `down` unless you intend to delete its database and other named-volume data.

`./forge.sh rebuild` builds all images without cache, starts the services in the background and waits for them to become healthy. Use `./forge.sh help` for all commands.

## Seeds and Persistent Data

PostgreSQL, Redis, collected static files, media and private exports use named volumes. Development and production use different Compose project names and therefore different volumes. Stopping or rebuilding containers does not reset those volumes.

SQL seed files are in `docker/postgres/seed/`. An empty directory is allowed. Each filename is applied once per database after migrations. Editing an applied file does not run it again, and deleting a seeded record does not restore it on restart. Budget types and tags belong to individual users and are not seeded globally.

The ownership migration requires an empty budget and stops without deleting data if types, tags or transactions already exist. Back up any existing data and plan its migration to the intended owners before upgrading; do not reset a database volume to work around this without deliberately choosing to discard its data.

The PostgreSQL image uses `POSTGRES_PASSWORD` when initializing a new data volume. Changing it in `.env.local` later does not change the password already stored in an existing database; update the database credentials deliberately before changing the setting.

## Production Configuration

Set `APP_ENV='prod'` in `.env.local` to select `env/prod/.env` and
`env/prod/compose.yml`. The production stack has separate volumes, no source
bind mounts and no published PostgreSQL port. nginx publishes ports 80 and 443;
allow both through the server firewall and security group.

The production settings configure `budgie.site`, HTTPS, secure cookies and
Resend SMTP. Add `RESEND_API_KEY` to `.env.local` and verify
the `budgie.site` domain with Resend before sending from `noreply@budgie.site`.
Follow the [Production Deployment](../deployment/production.md) guide to
prepare the server, bootstrap its certificate and configure automatic renewal.

With production selected, `/nowhere/` displays the custom 404 page. In development, Django displays its debug 404 instead.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| Docker is unreachable | Start Docker and check the daemon access and `docker` group requirements above. |
| A port is already allocated | Check which service owns it; change the appropriate host port in the selected environment settings. |
| A service is unhealthy or exits | Check `./forge.sh ps` and `./forge.sh logs web` or the relevant service's logs. Logs may contain sensitive information. |
| `DisallowedHost` / "Bad Request (400)" | Add the host to `DJANGO_ALLOWED_HOSTS` in the selected environment settings, then recreate the web container. |
| Database authentication fails after changing the password | The database volume may still have the original password; changing the environment file alone does not update it. |
| Fonts look plain | The Google Fonts CDN is unreachable. The layout still works with fallback fonts. |
| `REDIS_PASSWORD is missing or empty` | Add `REDIS_PASSWORD` to `.env.local`, as in `.env.local.example`. |
| `NOAUTH Authentication required` | A Redis client connected without the password. Use `./forge.sh redis`, which authenticates, or pass `REDIS_PASSWORD` to your tool. |
| Every signed-in page returns 500 | Redis is down; sessions are read from it. `/health/` shows `"redis": "error"`. Start it with `./forge.sh start redis`. |
| `worker` is unhealthy | Check `./forge.sh logs worker`. It waits for a healthy `web`, so also check `./forge.sh logs web`. |
| Exports stay pending | The worker is stopped or not consuming. Run `./forge.sh celery inspect active_queues`; it should list `celery` and `exports`. Queued tasks survive restarts and run once the worker is back. |
| `WARNING Memory overcommit must be enabled` in the Redis logs | Harmless in development. In production, set `vm.overcommit_memory = 1` on the host; see the [deployment guide](../deployment/production.md). |

`./forge.sh config --quiet` validates the merged Compose configuration without displaying it. The full `./forge.sh config` output includes resolved secrets; do not share it.
