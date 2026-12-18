<h1><img src="static/images/favicon.png" alt="" width="48"> BUDGIE</h1>

<p>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12"></a>
  <a href="https://www.djangoproject.com/"><img src="https://img.shields.io/badge/django-6.1-092E20?logo=django&logoColor=white" alt="Django 6.1"></a>
  <a href="https://getbootstrap.com/"><img src="https://img.shields.io/badge/bootstrap-5.3-7952B3?logo=bootstrap&logoColor=white" alt="Bootstrap 5.3"></a>
  <a href="https://www.postgresql.org/"><img src="https://img.shields.io/badge/postgresql-19-4169E1?logo=postgresql&logoColor=white" alt="PostgreSQL 19"></a>
  <a href="https://nginx.org/"><img src="https://img.shields.io/badge/nginx-1.30-009639?logo=nginx&logoColor=white" alt="nginx 1.30"></a>
  <a href="https://redis.io/"><img src="https://img.shields.io/badge/redis-8.12-FF4438?logo=redis&logoColor=white" alt="Redis 8.12"></a>
  <a href="https://docs.celeryq.dev/"><img src="https://img.shields.io/badge/celery-5.7-37814A?logo=celery&logoColor=white" alt="Celery 5.7"></a>
  <a href="https://gunicorn.org/"><img src="https://img.shields.io/badge/gunicorn-27.0-499848?logo=gunicorn&logoColor=white" alt="Gunicorn 27.0"></a>
  <a href="https://www.docker.com/"><img src="https://img.shields.io/badge/docker-compose-2496ED?logo=docker&logoColor=white" alt="Docker Compose"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT license"></a>
</p>

## Introduction

Budgie tracks a budget one month at a time. Every amount belongs to one of four categories - Income, Expenses, Savings or Investments - and the month page turns them into totals, a net figure and a savings rate.

**Live demo:** <https://budgie.site/>. Register an account to try it.

![Budgie demo](docs/screenshots/demo.gif)

## How It Works

Create **types** such as Salary, Groceries or ETF, each inside one of four fixed **categories**: Income, Expenses, Savings and Investments. Log **transactions** against them, optionally with **tags** like `summer-trip`. Each month page then shows the totals, the net amount and your savings rate.

- Monthly totals, net and savings rate, with previous and next month navigation
- Email-based accounts with private budgets, profiles and password recovery
- Permission-based member and staff roles
- REST API with token or session authentication and a Quick add dialog
- Tags that group spending across categories and months
- Search, filters, sorting and pagination over all transactions
- CSV exports of any filtered list, built in the background and downloaded privately
- A monthly summary email, which users can turn off
- A `/health/` endpoint that checks the database, Redis and the worker
- Server-side validation with clear messages, and protected deletes
- Light and dark themes with no custom JavaScript

| Month page | All transactions | Light theme |
| --- | --- | --- |
| ![Month page](docs/screenshots/month.png) | ![All transactions](docs/screenshots/transactions.png) | ![Light theme](docs/screenshots/month-light.png) |

## Technology Stack

- [Python](https://www.python.org/) and [Django](https://www.djangoproject.com/) power the application.
- [Bootstrap](https://getbootstrap.com/) provides the responsive UI.
- [PostgreSQL](https://www.postgresql.org/) stores application data.
- [Django REST framework](https://www.django-rest-framework.org/) provides the API.
- [Redis](https://redis.io/) stores the cache, sessions and task queue.
- [Celery](https://docs.celeryq.dev/) runs exports, emails and nightly cleanup in a worker, scheduled by Celery beat.
- [Gunicorn](https://gunicorn.org/) with [Uvicorn](https://www.uvicorn.org/) workers serves Django over ASGI; [nginx](https://nginx.org/) handles incoming requests and serves static, media and private export files.
- [Docker](https://www.docker.com/) and [Docker Compose](https://docs.docker.com/compose/) run the services together.

See the [architecture overview](docs/architecture/overview.md) for how the services fit together.

## Quick Start

Budgie runs with Docker Engine and the Compose plugin. Your user needs access to the Docker daemon.

```bash
git clone https://github.com/rheinitz/budgie.git
cd budgie
cp .env.local.example .env.local
```

For a local demo, you can use the copied `.env.local` unchanged and start the stack:

```bash
./forge.sh up --build --wait
```

The example secrets are public and insecure. Replace them before using real data or deploying the app; see the [installation guide](docs/getting-started/installation.md) for existing database volumes.

Open <http://127.0.0.1:8080/> and register via the login page. `./forge.sh ps` shows every service, including Redis, the Celery worker and beat. Each account has its own budget and starter types and tags. Development email is captured by Mailpit at <http://127.0.0.1:8025/>. If PostgreSQL port 5432 is already in use, change `POSTGRES_HOST_PORT` in `env/dev/.env` before starting. See the [installation guide](docs/getting-started/installation.md) for configuration and troubleshooting, and the [user guide](docs/getting-started/user-guide.md) for a first walk through.

Explore the API at <http://127.0.0.1:8080/api/v1/docs/> locally or
<https://budgie.site/api/v1/docs/> on the live site.

## Documentation

| | |
| --- | --- |
| [Getting Started](docs/getting-started/installation.md) | Installation, configuration and the [User Guide](docs/getting-started/user-guide.md) |
| [Architecture](docs/architecture/overview.md) | Apps, the [Data Model](docs/architecture/data-model.md), and [URLs, Views and Templates](docs/architecture/urls-and-views.md) |
| [REST API](docs/architecture/api.md) | Endpoints, authentication, filtering, exports and throttling |
| [Background Tasks](docs/architecture/background-tasks.md) | Redis, Celery tasks and schedule, exports and async views |
| [Development](docs/development/code-guide.md) | Code conventions and where to add a feature |
| [Deployment](docs/deployment/production.md) | How the live site is deployed, HTTPS and certificate renewal |
| [All docs](docs/README.md) | The full index and every screenshot |

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) for the branch and commit conventions and the checks to run first.

## License

[MIT](LICENSE) © 2026 rheinitz
