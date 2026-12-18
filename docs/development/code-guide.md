# Code Guide

[Docs home](../README.md) · Previous: [URLs, Views and Templates](../architecture/urls-and-views.md)

How the code is organized and the conventions new code should follow. For the workflow (branches, commits, pull requests), see [CONTRIBUTING](../../CONTRIBUTING.md).

## Conventions

- **PEP 8**, with imports grouped as standard library, third-party, then local.
- **Type hints** on every function and method.
- **Class-based views** by default. Function views only where there is no fitting generic view: `current_month`, `set_theme` and the async `health` and `export_status`.
- **Async views return JSON** and are only for requests that mostly wait on the network. See [Background Tasks](../architecture/background-tasks.md#async-views).
- **Rules live in models** (validators, `clean()`, `Meta`), **query logic in `TransactionQuerySet`**, **presentation in templates**.
- **Explicit `fields`** in every `ModelForm`, never `"__all__"`. Timestamps are never form fields.
- **Money is `Decimal`**, created from strings: `Decimal("0.01")`, never `Decimal(0.01)`.
- **No hard-coded internal URLs.** Use `{% url %}`, `reverse`, `reverse_lazy` or `get_absolute_url()`.
- **Catch specific exceptions only**: `ValueError` in the month helper, `RestrictedError` on delete, `InvalidOperation` and `TypeError` in the `money` filter.
- **Avoid shadowing built-ins.** A loop over types uses `budget_type`, not `type`.
- **Comments are short** and only explain what the code cannot show.

## Reusable Pieces

| Piece | File | What it does |
| --- | --- | --- |
| `TimeStampMixin` | `apps/common/models.py` | Abstract model adding `created_at` and `updated_at` |
| `OwnedMixin` | `apps/common/models.py` | Abstract model adding a required user owner |
| `OwnedFormMixin` | `apps/common/forms.py` | Sets the owner before model validation |
| `OwnerQuerysetMixin`, `OwnerFormMixin` | `apps/common/mixins.py` | Scope views and supply the current user to forms |
| `BootstrapFormMixin` | `apps/common/forms.py` | Adds `form-control`, `form-select` or `form-check-input` to every widget |
| `DisabledFieldsMixin` | `apps/common/forms.py` | Disables every field; turns a model form into a read-only delete form |
| `OwnerDeleteView` | `apps/common/mixins.py` | Scopes delete views to the owner and passes the instance and owner to the form |
| `MonthMixin` | `apps/common/mixins.py` | Validates `year` / `month` in `dispatch()` and adds previous and next months to the context |
| `TransactionMonthRedirectMixin` | `apps/transactions/mixins.py` | Sends the user to the transaction's month after create, edit or delete |
| `get_month_start_or_404`, `shift_month` | `apps/common/utils.py` | Month arithmetic without extra packages |
| `money` filter | `apps/common/templatetags/budgie_tags.py` | Formats a number as `1,234.56 €`; returns an empty string for bad input |
| `totals_cards` inclusion tag | `apps/common/templatetags/budgie_tags.py` | Renders the six totals cards and the allocation bar from a `CategoryTotals` |
| `theme` context processor | `apps/common/context_processors.py` | Exposes `theme` and `other_theme` to every template |
| `filter_values` | `apps/transactions/forms.py` | Turns cleaned list filters into JSON-friendly values for hidden inputs and exports |
| `request_export` | `apps/reports/services.py` | Checks the export limit, creates the export and queues its task after commit |
| `accel_response` | `apps/reports/downloads.py` | Hands a private file to nginx with `X-Accel-Redirect` after the view has checked access |

A delete form is one line because the mixins do the work:

```python
class TypeDeleteForm(DisabledFieldsMixin, TypeForm):
    pass
```

## Access and Ownership

`LoginRequiredMiddleware` protects views by default. Mark deliberately public
function views with `login_not_required`, or decorate a class-based view's
`dispatch` using `method_decorator`. Django's authentication views handle
their own public access.

Use `PermissionRequiredMixin` with the appropriate permission on budget
class-based views. Combine it with `OwnerQuerysetMixin` to scope reads and
edits, and `OwnerFormMixin` to pass the current user to forms. `OwnedFormMixin`
sets the owner before model validation; transaction forms also restrict
related type and tag choices. `OwnerDeleteView` combines these ownership
helpers for delete confirmations.

Templates use `perms` to hide unavailable links, but the view must enforce the
permission and ownership checks independently. Admin access follows its own
permissions and is not owner-scoped. See the [role matrix](../architecture/overview.md#roles-and-access).

## API Endpoints

API views bypass the login middleware so DRF can authenticate tokens and return
API errors rather than an HTML redirect. Budget endpoints use `BudgetApiMixin`
for authentication, `BudgetModelPermissions` (including view permissions),
`IsOwner`, and owner-scoped querysets. `OwnedPrimaryKeyRelatedField` restricts
related IDs to the caller. Serializers validate inputs and define the JSON
shape; summary calculations reuse `TransactionQuerySet.totals()`.

For a new endpoint, choose its authentication and permissions explicitly,
scope any budget data and related choices to the owner, add a named API route,
and test both allowed and denied access. Update the schema and run
`./forge.sh manage spectacular --validate --fail-on-warn`. See the
[API guide](../architecture/api.md).

## Forms

| Form | Notable behavior |
| --- | --- |
| `TypeForm` | Locks `category` once the type has transactions; a disabled field ignores tampered POST data |
| `TagForm` | `clean_name()` lowercases the name and joins words with hyphens before the model's pattern check |
| `TransactionForm` | `step="0.01"` but no HTML `min` or `max`, so the server's error messages are the ones the user sees |
| `TransactionFilterForm` | A plain `forms.Form` used with GET; `clean()` rejects a start date after the end date. Exports reuse it, so they follow the same rules |

Every form sets labels, placeholders where useful, help texts and custom error messages in `Meta`. The shared `partials/form_fields.html` renders fields, help text and errors the same way everywhere.

## Background Tasks

Write tasks with `@shared_task` in the app's `tasks.py`:

- Pass IDs and primitives, never model instances. Messages are JSON only.
- Enqueue from views with `transaction.on_commit`, so the worker never looks for
  a row that is not committed yet.
- Make every task idempotent. Tasks are acknowledged after they finish, so a
  crash runs them again.
- Retry only errors that a retry can fix, with `autoretry_for`, backoff and
  `max_retries`. Mark the record failed with a short, user-safe message and log
  the traceback.

`config.test_runner.BudgieTestRunner` points the cache at Redis DB 3 and
Celery at an in-memory broker. Call task functions directly in tests; patch
`apply_async` or `delay` in view tests and run commit hooks with
`captureOnCommitCallbacks(execute=True)`. Test async views with
`self.async_client` in `async def` tests. See
[Background Tasks](../architecture/background-tasks.md#testing).

## Theme Switch without JavaScript

```mermaid
sequenceDiagram
    participant Browser
    participant SetTheme as set_theme view
    participant Page as Any page
    Browser->>SetTheme: GET /theme/light/?next=/transactions/
    SetTheme-->>Browser: 302 to /transactions/ and Set-Cookie theme=light
    Browser->>Page: GET /transactions/ with the cookie
    Page-->>Browser: html data-bs-theme="light"
```

Bootstrap 5.3 reads `data-bs-theme` on `<html>`. The context processor falls back to dark for a missing or tampered cookie.

## Styles

`templates/base.html` loads four stylesheets after Bootstrap, in this order. There is no build step.

| File | Contents |
| --- | --- |
| `static/css/theme.css` | Fonts and the color variables for both themes. Must load first. |
| `static/css/layout.css` | Background, typography, navbar and footer |
| `static/css/components.css` | Cards, stat cards, lists, buttons, forms, tables, badges, progress bars |
| `static/css/pages.css` | Detail lists, the home hero and steps, reduced-motion overrides. Must load last. |

Section comments in the CSS use one block style:

```css
/* 
------------------------------------------------------------------------
   Section name
------------------------------------------------------------------------
*/
```

## Adding a Feature

1. Put the model rules in the model, and query logic in `TransactionQuerySet` if it touches transactions.
2. With the development stack running, run `./forge.sh manage makemigrations` and commit the migration with the model change.
3. Write the view as a generic CBV, reusing the mixins above.
4. Add a named route in the app's `urls.py`, and link to it from an existing page so nothing is orphaned.
5. Extend `base.html` and reuse the partials.
6. Run the checks in [CONTRIBUTING](../../CONTRIBUTING.md#before-you-open-a-pull-request).
