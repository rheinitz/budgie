# Data Model

[Docs home](../README.md) · Previous: [Overview](overview.md) · Next: [URLs, Views and Templates](urls-and-views.md)

## Relations

```mermaid
erDiagram
    USER ||--|| PROFILE : "has"
    USER ||--o{ TYPE : "owns"
    USER ||--o{ TAG : "owns"
    USER ||--o{ TRANSACTION : "owns"
    USER ||--o{ EXPORT : "owns"
    TYPE ||--o{ TRANSACTION : "has"
    TAG }o--o{ TRANSACTION : "labels"
    USER {
        string email "unique, case-insensitive"
        boolean is_active
        boolean is_staff
    }
    PROFILE {
        string display_name "optional"
        string avatar "optional public media"
        boolean monthly_summary "default true"
    }
    TYPE {
        string category "income, expense, savings or investments"
        string name "2-40 chars, unique per owner and category"
    }
    TAG {
        string name "unique per owner, lowercase slug"
        string color "Bootstrap color"
    }
    TRANSACTION {
        decimal amount "at least 0.01"
        date date "not in the future"
        string description "optional"
    }
    EXPORT {
        uuid id "random, not guessable"
        string status "pending, running, ready or failed"
        json filters "list page filter names"
        file file "private storage"
    }
```

- **Transaction to Type** is many-to-one with `on_delete=RESTRICT`: a type that still has transactions cannot be deleted.
- **Transaction to Tag** is many-to-many and optional. Deleting a tag removes only the links.
- Each `Type`, `Tag` and `Transaction` has a required `owner` foreign key to `settings.AUTH_USER_MODEL`; deleting the user deletes their budget. Forms only offer that user's types and tags.
- Each user has one profile, created when the user is created and deleted with the user.
- Each `Export` has a required owner; deleting the user deletes their exports and, after commit, their files.
- All three models inherit `created_at` and `updated_at` from the abstract `TimeStampMixin` in `apps/common/models.py`.

## User and Profile

`apps/accounts/models.py` defines the custom `User` and `Profile` models.
Users sign in with their unique email address, enforced case-insensitively;
passwords are stored as hashes. New non-staff users receive the Members role.

`Profile` has an optional display name and avatar. Its name falls back to the
part of the email before `@`. Avatars must be valid JPEG, PNG or WebP files up
to 2 MB; they are public media, not private files. Profile timestamps come from
`TimeStampMixin`. `monthly_summary` ("Email me a monthly summary") defaults to
on, in Python and in the database, and is editable on the profile form.

## Export

`apps/reports/models.py`

| Field | Rules |
| --- | --- |
| `id` | Random UUID primary key, so export URLs cannot be guessed |
| `status` | `pending`, `running`, `ready` or `failed` (`ExportStatus`), default `pending` |
| `filters` | JSON with the list page's filter names: `q`, `category`, `tag` (ID), `start`, `end` (ISO dates), `sort` |
| `file` | `<id>.csv` in the `exports` storage under `PRIVATE_ROOT`; the storage has no URL |
| `row_count` | Set when ready |
| `error` | Short message safe to show users; tracebacks stay in the worker logs |
| `task_id`, `started_at`, `finished_at`, `expires_at` | Celery task ID and timestamps; finished exports expire after seven days |

Ordered newest first, with an index on `(status, expires_at)` for the nightly
cleanup. `is_active` is true while pending or running. The lifecycle is
described in [Background Tasks](background-tasks.md#exports).

## Category

`apps/categories/choices.py` defines the four fixed buckets as `TextChoices`: `income`, `expense`, `savings`, `investments`. They live in code, not in a table, because the totals depend on exactly these four. The `badge_color` property maps each one to a Bootstrap color (success, danger, primary, info).

## Type

`apps/categories/models.py`

| Field | Rules |
| --- | --- |
| `category` | One of the four categories |
| `name` | 2-40 characters |

- `Meta.unique_together = [("owner", "category", "name")]` keeps names unique per owner and category in the database.
- `clean()` also rejects the same name in a different letter case, such as `groceries` next to `Groceries`.
- `__str__` returns, for example, `Expense - Groceries`, which is what the transaction form's dropdown shows.
- `category_choice` returns the `Category` member, so templates can use its label and badge color.

## Tag

`apps/tags/models.py`

| Field | Rules |
| --- | --- |
| `name` | Unique per owner, 2-30 characters, pattern `^[a-z0-9]+(?:-[a-z0-9]+)*$` |
| `color` | One of the `TagColor` choices, default `secondary` |

`TagForm` normalizes the input before the model validates it: `Summer Trip` becomes `summer-trip`.

## Transaction

`apps/transactions/models.py`

| Field | Rules |
| --- | --- |
| `type` | Required foreign key to `Type`, `RESTRICT` on delete |
| `tags` | Optional many-to-many to `Tag` |
| `amount` | `DecimalField(max_digits=10, decimal_places=2)`, at least `Decimal("0.01")` |
| `description` | Up to 200 characters, optional |
| `date` | Defaults to today, `validate_not_in_future`, indexed |

Ordered newest first (`-date`, `-created_at`). The `category` property returns the type's category. `get_month_url()` and `get_absolute_url()` give the redirect targets.

## TransactionQuerySet

`apps/transactions/querysets.py`, attached with `objects = TransactionQuerySet.as_manager()`. Every filter method returns the QuerySet unchanged when its argument is empty, so they chain safely.

| Method | Purpose |
| --- | --- |
| `for_month(year, month)` | Transactions in one calendar month |
| `with_related()` | `select_related("type")` and `prefetch_related("tags")` to avoid N+1 queries |
| `search(text)` | Description or type name contains the text |
| `in_category(category)` | Filter on `type__category` |
| `with_tag(tag)` | Transactions carrying one tag |
| `between(start, end)` | Inclusive date range; either end may be empty |
| `apply_filters(filters)` | The list page's filters by name, sorted with `-pk` as a tie-breaker; shared by the list page, the API and exports |
| `totals_by_category()` | One `GROUP BY` query; returns all four categories, using 0.00 for missing ones |
| `totals()` | Wraps the sums in `CategoryTotals` |
| `total_amount()` | Plain sum, 0.00 when empty |

`totals_by_category()` calls `.order_by()` first. Without it, a sorted list would add the sort field to the `GROUP BY` and split the groups.

## How Totals Are Calculated

`CategoryTotals` in `apps/transactions/totals.py` exposes the four sums plus:

```math
\text{net} = \text{income} - \text{expenses} - \text{savings} - \text{investments}
```

```math
\text{savings rate} = \frac{\text{savings} + \text{investments}}{\text{income}} \times 100
```

- The rate is rounded to one decimal place and is `None` (shown as a dash) when income is 0.
- Net can be negative, and the rate can exceed 100%. Both are shown as calculated.
- Money is always `Decimal`, created from strings such as `Decimal("0.01")`, never from floats.
- The currency symbol `€` comes from `CURRENCY_SYMBOL` in `apps/common/constants.py`.

The same object feeds the month page, the filtered list and the tag pages. On a filtered list it totals only the matching rows.
