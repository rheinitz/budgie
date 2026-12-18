# Architecture Overview

[Docs home](../README.md) · Next: [Data Model](data-model.md)

Budgie is a server-rendered Django project. Every page is an HTML template, every change is a regular form POST, and the only JavaScript is the Bootstrap bundle that powers the mobile navbar.

## Stack

| Layer | Choice |
| --- | --- |
| Language | Python 3.12 |
| Framework | Django 6.1 (class-based views, ModelForms, the template engine) |
| Application server | Gunicorn |
| Reverse proxy | nginx |
| Database | PostgreSQL |
| Containers | Docker Compose, managed by `forge.sh` |
| Settings | Environment files loaded by `forge.sh` |
| UI | Bootstrap 5.3 from the jsDelivr CDN, four project stylesheets, Google Fonts |

## Container Flow

```text
Browser → nginx → Gunicorn / Django → PostgreSQL
             ↘ static and media volumes
```

nginx serves static and media files and forwards application requests to the web service. On startup, the web container waits for PostgreSQL, runs migrations and applies new SQL seed files, collects static files, and starts Gunicorn. An advisory lock serializes preparation when multiple web containers start together.

The root `compose.yml` defines the shared services. `forge.sh` selects `env/dev/compose.yml` or `env/prod/compose.yml` based on `APP_ENV` in `.env.local`; the selected overlay adds environment-specific settings. Development mounts the source and publishes PostgreSQL and nginx on localhost. Production keeps web and PostgreSQL on an internal network and connects nginx to a separate edge network.

PostgreSQL data, collected static files and media each have named volumes. Development and production use different Compose project names and volumes. See the [installation guide](../getting-started/installation.md) for commands, seeds and production limitations.

## Apps

Each app has one responsibility.

| App | Responsibility |
| --- | --- |
| `common` | Home and about pages, the theme switch, shared helpers and ownership and timestamp mixins, and the `SeedFile` record of applied SQL seeds. |
| `categories` | The fixed `Category` choices and the `Type` model with full CRUD under `/types/`. |
| `tags` | The `Tag` model with full CRUD under `/tags/`. |
| `transactions` | The `Transaction` model, its chainable QuerySet, the totals object, full CRUD, the month page and the filtered list. |
| `accounts` | Email-based accounts, profiles, registration and login. |

Budget views limit data to the signed-in owner. Django admin users with budget permissions can still manage all users' budget records; uploaded media is served separately by nginx.

## Dependencies

```mermaid
flowchart LR
    transactions --> categories
    transactions --> tags
    transactions --> common
    categories --> common
    tags --> common
```

- `common` never imports a feature app.
- `categories` and `tags` never import `transactions`. They reach transactions through the reverse relation `related_name="transactions"`, for example `tag.transactions.totals()`.
- Reverse managers are built from `Transaction`'s default manager, so every `TransactionQuerySet` method works on them without an import.

## Request Flow

Example: `GET /transactions/2026/11/`.

```mermaid
sequenceDiagram
    participant Browser
    participant Nginx
    participant Gunicorn
    participant URLconf as config/urls.py
    participant View as MonthTransactionsView
    participant QS as TransactionQuerySet
    participant Template as transaction_month.html
    Browser->>Nginx: GET /transactions/2026/11/
    Nginx->>Gunicorn: Proxy request
    Gunicorn->>URLconf: Pass request to Django
    URLconf->>View: include("apps.transactions.urls") matches year=2026, month=11
    View->>View: MonthMixin.dispatch() validates the month or raises Http404
    View->>QS: for_month(2026, 11).with_related()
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
├── config/          settings.py, urls.py, wsgi.py, asgi.py
├── apps/
│   ├── common/          views, urls, mixins, forms, utils, constants, context_processors, templatetags/
│   ├── categories/      choices, models, forms, views, urls, admin
│   ├── tags/            choices, models, forms, views, urls, admin
│   └── transactions/    models, querysets, totals, validators, choices, mixins, forms, views, urls, admin
├── templates/       base.html, 404.html, partials/, common/, categories/, tags/, transactions/
├── static/          css/ (theme, layout, components, pages), images/favicon.png
├── docker/          nginx, web and PostgreSQL container files and SQL seeds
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
