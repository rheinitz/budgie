# Architecture Overview

[Docs home](../README.md) · Next: [Data Model](data-model.md)

Budgie is primarily a server-rendered Django project. Pages use HTML templates
and regular forms; the month page also offers a JavaScript Quick add dialog
backed by the REST API. Bootstrap powers the navbar and dialog. Exports,
summary emails and cleanup run in a Celery worker; see
[Background Tasks](background-tasks.md).

## Stack

| Layer | Choice |
| --- | --- |
| Language | Python 3.12 |
| Framework | Django 6.1 (class-based views, ModelForms, the template engine) |
| Application server | Gunicorn with Uvicorn workers (ASGI) |
| Reverse proxy | nginx |
| Database | PostgreSQL, through psycopg's connection pool in `web` |
| Cache, sessions and queue | Redis |
| Background tasks | Celery worker and beat |
| Containers | Docker Compose, managed by `forge.sh` |
| Settings | Environment files loaded by `forge.sh` |
| UI | Bootstrap 5.3 from the jsDelivr CDN, four project stylesheets, Google Fonts |

## Container Flow

```text
Browser → nginx → Gunicorn / Uvicorn → Django → PostgreSQL
             ↘ static, media and private volumes   ↕
                                                 Redis ← worker, beat
```

nginx serves static and media files, sends private exports after Django checks
the owner, and forwards application requests to the web service. On startup,
the web container waits for PostgreSQL, runs migrations and applies new SQL
seed files, collects static files, and starts Gunicorn with Uvicorn workers. An
advisory lock serializes preparation when multiple web containers start
together. `worker` and `beat` use the same image, skip that preparation and
start after `web` is healthy.

The root `compose.yml` defines the shared services. `forge.sh` selects `env/dev/compose.yml` or `env/prod/compose.yml` based on `APP_ENV` in `.env.local`; the selected overlay adds environment-specific settings. Development mounts the source and publishes PostgreSQL and nginx on localhost. Production keeps PostgreSQL and Redis on the internal app network; nginx, web and worker also join the edge network, allowing web and the worker to reach Resend SMTP.

PostgreSQL data, Redis data, collected static files, media and private exports each have named volumes. Development and production use different Compose project names and volumes. See the [installation guide](../getting-started/installation.md) for commands, seeds and production limitations.

## Apps

Each app has one responsibility.

| App | Responsibility |
| --- | --- |
| `common` | Home and about pages, the theme switch, shared helpers and ownership and timestamp mixins, and the `SeedFile` record of applied SQL seeds. |
| `categories` | The fixed `Category` choices and the `Type` model with full CRUD under `/types/`. |
| `tags` | The `Tag` model with full CRUD under `/tags/`. |
| `transactions` | The `Transaction` model, its chainable QuerySet, the totals object, full CRUD, the month page and the filtered list. |
| `api` | Versioned REST endpoints, authentication, serializers and permissions for budget data and exports. |
| `reports` | CSV exports with private downloads, monthly summary emails and their Celery tasks. |
| `accounts` | Email-based users, profiles, authentication, password reset and roles. |

## Roles and Access

`LoginRequiredMiddleware` makes views private by default. Home, about, theme
switching, login, registration and password reset are public. Budget views
check the relevant permission and scope records to the signed-in owner; forms
also restrict type and tag choices to that owner.

The groups below are synchronized from `accounts.roles.ROLE_PERMISSIONS` after
migrations. A new non-staff user joins Members. Permissions from multiple groups
are combined; staff status is separately required to enter Django admin.

| Group | Budget permissions | Account and admin permissions |
| --- | --- | --- |
| Members | View and edit own types, tags and transactions; request and download own exports | View and edit own profile; delete own non-staff account |
| Read-only members | View own types, tags and transactions; request and download own exports | View own profile |
| Support | None | View users and profiles; change a user's active status in admin |
| Auditors | View budget records and own exports | View users, profiles, groups and admin logs |

Budget views always use the current owner, including for staff. Admin is
different: staff with budget permissions can view or manage records across
owners according to their permissions. Superusers have all permissions.
Uploaded profile pictures are served as public media by nginx, not protected by
budget ownership checks. Exports are private: they live outside `/media/` and
are sent only after the download view checks the owner.

## Signals

| Signal | Sender | Effect |
| --- | --- | --- |
| `post_save` | User | Create a profile and starter types and tags for each new user; assign Members to new non-staff, non-superusers |
| `post_migrate` | `AccountsConfig` | Synchronize role group permissions |
| `pre_save`, `post_save`, `post_delete` | Profile | Remember replaced avatars and delete replaced or removed files after the database transaction commits |
| `post_delete` | Export | Delete the export's file after the database transaction commits |

The user-creation receivers skip raw saves. Bulk user creation, queryset
`update()` and raw SQL do not emit these model save signals, so they bypass
the corresponding setup.

## Dependencies

```mermaid
flowchart LR
    transactions --> categories
    transactions --> tags
    transactions --> common
    categories --> common
    tags --> common
    accounts --> common
    reports --> transactions
    reports --> accounts
    reports --> common
    api --> reports
```

- `common` never imports a feature app.
- `api` imports the budget apps, `reports` and `common`; the other apps do not import `api`.
- `reports` imports models, querysets, forms and mixins from the budget apps, `accounts` and `common`. Only `api` imports `reports`; `accounts` lists `reports` permissions only as strings in `roles.py`.
- `categories` and `tags` never import `transactions`. They reach transactions through the reverse relation `related_name="transactions"`, for example `tag.transactions.totals()`.
- Reverse managers are built from `Transaction`'s default manager, so every `TransactionQuerySet` method works on them without an import.

## Request Flow

API requests follow nginx → Gunicorn and Uvicorn → DRF authentication → model permissions
→ owner-filtered queryset → serializer. See the [API guide](api.md).

Example: `GET /transactions/2026/11/`.

```mermaid
sequenceDiagram
    participant Browser
    participant Nginx
    participant Gunicorn as Gunicorn (Uvicorn worker)
    participant URLconf as config/urls.py
    participant View as MonthTransactionsView
    participant QS as TransactionQuerySet
    participant Template as transaction_month.html
    Browser->>Nginx: GET /transactions/2026/11/
    Nginx->>Gunicorn: Proxy request
    Gunicorn->>URLconf: Pass request to Django
    URLconf->>View: include("apps.transactions.urls") matches year=2026, month=11
    View->>View: MonthMixin.dispatch() validates the month or raises Http404
    View->>QS: filter by owner, then for_month(2026, 11).with_related()
    View->>QS: totals() runs one GROUP BY query
    View->>Template: transactions, totals, previous and next month
    Template-->>Gunicorn: HTML
    Gunicorn-->>Nginx: HTTP response
    Nginx-->>Browser: HTML
```

1. `config/urls.py` matches `transactions/` and hands the rest to `apps/transactions/urls.py`.
2. That URLconf matches `<int:year>/<int:month>/` and calls `MonthTransactionsView`.
3. `MonthMixin.dispatch()` turns the year and month into a date, or raises `Http404` for something like month 13.
4. `get_queryset()` builds a lazy QuerySet. No SQL runs yet.
5. `get_context_data()` adds the totals and the previous and next months.
6. Rendering the table runs one JOIN for the types and one query for the tags. The page needs about three queries no matter how many transactions the month has.

## Project Layout

```text
Budgie/
├── config/          settings.py, urls.py, asgi.py, wsgi.py, celery.py, workers.py, test_runner.py
├── apps/
│   ├── common/          views, urls, mixins, forms, utils, constants, context_processors, templatetags/
│   ├── categories/      choices, models, forms, views, urls, admin
│   ├── tags/            choices, models, forms, views, urls, admin
│   ├── transactions/    models, querysets, totals, validators, choices, mixins, forms, views, urls, admin
│   ├── api/             serializers, permissions, views, urls and pagination
│   ├── reports/         exports, summaries, tasks, services, downloads, views, management command
│   └── accounts/        users, profiles, roles, signals, forms, views, urls, admin
├── templates/       base.html, error pages, partials/ and app templates including accounts/
├── static/          css/ (theme, layout, components, pages), js/, images/favicon.png
├── docker/          nginx, web, Redis and PostgreSQL container files and SQL seeds
├── env/             dev and prod settings and Compose overlays
├── docs/            this documentation and the screenshots
├── compose.yml      shared container services
├── .env             shared non-sensitive settings
├── .env.local.example  template for environment selection and secrets
├── forge.sh         environment loader and Compose commands
├── requirements.txt
└── manage.py
```

Continue with the [data model](data-model.md).
