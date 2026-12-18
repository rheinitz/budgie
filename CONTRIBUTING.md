# Contributing to Budgie

Thanks for taking the time to help. This guide covers setup, the project rules, and what a pull request needs before review.

## Getting Set Up

Follow the [installation guide](docs/getting-started/installation.md), then read the [Architecture Overview](docs/architecture/overview.md) and the [Code Guide](docs/development/code-guide.md). They explain where things live and which mixins to reuse.

## Reporting Bugs and Ideas

Open an [issue](https://github.com/rheinitz/budgie/issues) and include:

- what you did, what you expected, and what happened;
- the page URL, and a screenshot if it is visual;
- your OS and Python version for setup problems.

## Project Rules

These keep the project within its scope. Please discuss before breaking one.

- **Keep seeds deliberate.** Use numbered SQL files in `docker/postgres/seed/` for shared defaults or corrections; applied files are tracked by name and are not rerun when edited. Per-user starter types and tags are created when a user is created, not by global SQL seeds.
- **Protect private data.** Views require login by default. Budget views must also check permissions and scope records and form choices to the current owner; hiding a link is not access control.
- **Protect API data.** Use `BudgetApiMixin` for budget endpoints, restrict related IDs to the caller, and test authorization and ownership.
- **Keep JavaScript minimal.** Quick add and the export status page use plain scripts without a build step; keep every workflow usable without JavaScript.
- **Keep tasks safe to repeat.** New Celery tasks take IDs, not model instances, are enqueued with `transaction.on_commit`, and are idempotent, because a crashed task runs again.
- **Async views return JSON only.** Use them only for requests that mostly wait, such as health checks or long polling; pages stay synchronous.
- **No new packages** beyond those in `requirements.txt` without agreement in an issue first.
- **Never commit** `.env.local`, database data, the virtual environment or local notes. The shared `.env` and `env/*/.env` files contain non-sensitive settings and are tracked.

## Branches

Branch from `main` and name the branch after the kind of change:

| Prefix | Use for |
| --- | --- |
| `feat/` | New behavior, for example `feat/month-summary` |
| `fix/` | Bug fixes |
| `refactor/` | Code changes that keep behavior, for example `refactor/types-and-transactions` |
| `style/` | CSS and visual changes |
| `docs/` | Documentation only |
| `chore/` | Settings, dependencies, tooling |

## Commits

Use [Conventional Commits](https://www.conventionalcommits.org/) with the same prefixes: `feat:`, `fix:`, `refactor:`, `style:`, `docs:`, `chore:`.

```text
feat: filter, sort and paginate transactions
fix: keep filters when changing page
docs: add architecture overview
```

Keep each commit to one logical change. Stage explicit paths and check `git status` before committing.

## Code Style

The [Code Guide](docs/development/code-guide.md#conventions) lists the conventions. In short: PEP 8, type hints everywhere, class-based views, explicit form `fields`, `Decimal` from strings, and `{% url %}` instead of hard-coded paths.

## Before You Open a Pull Request

Start the development stack using the installation guide, then run these from the project root:

```bash
./forge.sh manage check
./forge.sh manage makemigrations --check --dry-run
./forge.sh manage spectacular --validate --fail-on-warn
./forge.sh manage test
```

Then check by hand:

1. Every page you touched is reachable through links and shows the navbar and footer.
2. Forms show Django's error messages for bad input, not just browser warnings.
3. The page works in both light and dark themes and on a narrow screen.
4. Empty states make sense when there are no matching transactions.
5. If the change is visible, update the screenshots in [`docs/screenshots/`](docs/screenshots/) and the docs that mention it.

## Pull Requests

- Target `main` and keep the PR focused on one change.
- Describe what changed and why, and how you tested it.
- Add screenshots for visual changes.
- Link the issue it closes, for example `Closes #12`.

## Contributors

Budgie is maintained by [@rheinitz](https://github.com/rheinitz). Everyone who has contributed is listed on the [contributors page](https://github.com/rheinitz/budgie/graphs/contributors).
