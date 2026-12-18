# Budgie documentation

Start with the [project README](../README.md) for a quick look. These pages go deeper.

## Getting Started

| Page | What it covers |
| --- | --- |
| [Installation](getting-started/installation.md) | Container setup, configuration and troubleshooting |
| [User Guide](getting-started/user-guide.md) | A first walk through the app: types, tags, transactions, the month page |

## Deployment

| Page | What it covers |
| --- | --- |
| [Production Deployment](deployment/production.md) | Debian EC2 setup, HTTPS bootstrap, certificate renewal and troubleshooting |

## Architecture

| Page | What it covers |
| --- | --- |
| [Overview](architecture/overview.md) | Apps, dependencies, the request flow and the project layout |
| [Data Model](architecture/data-model.md) | Models, relations, validation rules and how totals are calculated |
| [URLs, Views and Templates](architecture/urls-and-views.md) | Every route, the view behind it and the template it renders |

## Development

| Page | What it covers |
| --- | --- |
| [Code Guide](development/code-guide.md) | Conventions, reusable mixins, the QuerySet, forms, template tags, theme and CSS |
| [Contributing](../CONTRIBUTING.md) | Branches, commits and the checks to run before a pull request |

## Screenshots

All images live in [`screenshots/`](screenshots/). They were taken with sample budget records entered for the demo; a fresh account starts with no types, tags or transactions.

| | |
| --- | --- |
| ![Home](screenshots/home.png) | ![Month page](screenshots/month.png) |
| Home | Month page |
| ![All transactions](screenshots/transactions.png) | ![Types](screenshots/types.png) |
| All transactions | Types grouped by category |
| ![Tag detail](screenshots/tag-detail.png) | ![Light theme](screenshots/month-light.png) |
| Tag detail | Light theme |
| ![Transaction form](screenshots/transaction-form.png) | ![Validation errors](screenshots/form-errors.png) |
| Transaction form | Server-side validation |
| ![Locked category](screenshots/type-locked.png) | |
| Locked category on a type with transactions | |
