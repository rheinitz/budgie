# User Guide

[Docs home](../README.md) · Previous: [Installation](installation.md) · Next: [Architecture Overview](../architecture/overview.md)

Budgie tracks one month at a time. Every amount you enter lands in one of four fixed **categories**, and the month page turns them into totals, a net figure and a savings rate.

## Three Ideas

| Idea | What it is | Examples |
| --- | --- | --- |
| **Category** | One of four fixed buckets. Decides how an amount counts in the totals. | Income, Expense, Savings, Investments |
| **Type** | A name inside one category. Every transaction has exactly one. | Salary, Groceries, Emergency Fund, Stocks |
| **Tag** | An optional label that groups transactions across categories and months. | `needs`, `wants`, `summer-trip` |

Amounts are always positive. A 50 € grocery bill and a 50 € salary are both entered as `50.00`; the type's category decides whether the money came in or went out.

## First Steps

Select **Log in**, then **Register**, and enter your email and password. You are
signed in after registering; use your email and password to log in later.
Each account has its own types, tags and transactions, including starter types
and tags. Every step below starts from a link in the navbar or on the home page.

1. **Create a type.** Open **Types** and add a type such as `Freelance` or `Groceries`.
2. **Create a tag (optional).** Open **Tags**, then add one. Type `Summer Trip` and it is saved as `summer-trip`.
3. **Add a transaction.** Click **Add transaction**, pick a type, enter an amount and a date, and optionally select tags with Ctrl+click (Cmd+click on Mac). After saving you land on that transaction's month.
4. **Review the month.** Use **This month** on the home page, then Previous / Next to move between months.

![Adding a transaction](../screenshots/transaction-form.png)

## Your Account

Open the user menu in the navbar to view or edit your profile, change your
password, or log out. A profile can have a display name and a JPEG, PNG or WebP
picture up to 2 MB. Profile pictures are served as public media; do not upload
anything private. Available menu options depend on your permissions.

If you forget your password, select **Forgot password?** on the login page,
enter your email, and follow the link in the message to set a new password.
The confirmation page looks the same whether or not an account exists. In
development, find the message in Mailpit rather than your inbox. Used or
expired links cannot be reused; request another if needed.

Your profile also has **Email me a monthly summary**, on by default. On the
1st of each month, Budgie emails last month's totals, with links to the month
page and your profile. Months without transactions send nothing. Turn it off on
**Edit profile**; your profile page shows the current choice.

To delete a non-staff account, choose **Delete account** from the user menu and
confirm with your current password. This permanently deletes the account,
profile, picture, transactions, types and tags. Staff accounts cannot use
self-service deletion.

## The Month Page

![Month page](../screenshots/month.png)

With permission to add transactions, use **Quick add** to enter a transaction
without leaving the month page. Select a type and optional tags, then save.
Transactions dated in the displayed month update the table and totals; for a
different month, follow the link in the confirmation. The regular **Add
transaction** page remains available without JavaScript.

| Card | Meaning |
| --- | --- |
| Income, Expenses, Savings, Investments | Sum of the month's transactions in each category |
| Net | Income minus Expenses, Savings and Investments. Shown in red when negative. |
| Savings rate | (Savings + Investments) / Income, as a percentage. A dash when there is no Income. |

The bar below the cards shows how Income was split between Expenses, Savings and Investments.

## API Access

The [API documentation](../architecture/api.md) explains how to obtain and
revoke an API token, use session or token authentication, and manage your
transactions. Swagger is available at `/api/v1/docs/`.

## All Transactions

**Transactions** in the navbar lists every transaction with filters for text (description or type name), category, tag and a date range, plus sorting and 10, 20, 50 or 100 rows per page. Pagination keeps the filters in the URL, so a filtered page can be bookmarked.

The cards above the list total **only the rows that match the filter**. With only Expenses selected, Income is 0, so Net is negative and the Savings rate is a dash. That is expected.

![All transactions](../screenshots/transactions.png)

## Exporting Transactions

On **Transactions**, set the filters you want, then select **Export CSV**. The
export uses the filters behind the list, not the page you are on, so it
contains every matching row. The export page shows **Pending** and **Running**
while it is built, then **Ready** with a **Download CSV** button; it updates by
itself. Find earlier exports under **Exports** in the user menu.

- The file has the columns `date, category, type, amount, description, tags`.
- Text that starts with `=`, `+`, `-` or `@` gets a leading `'`, so
  spreadsheets show it instead of running it as a formula.
- Exports are private: only you can download them. They are deleted 7 days
  after they finish.
- You can have three exports in progress at a time.

Exports are also available through the [API](../architecture/api.md#exports).

## Tags

A tag's page lists every transaction carrying it, across all months, with the same cards. Its **total cost** is the sum of the tagged expenses, which answers questions like "what did the trip cost?".

![Tag detail](../screenshots/tag-detail.png)

## Editing and Deleting

Every type, tag and transaction has Edit and Delete links on its detail page. Each delete goes through a confirmation page that shows the record in read-only fields.

- **Types with transactions are protected.** Their category is locked on the edit form, and the delete page explains why it cannot be deleted. Move or delete the transactions first.
- **Deleting a tag** only removes the label. Its transactions stay.
- **Deleting a transaction** returns you to its month.

![Locked category](../screenshots/type-locked.png)

## Validation

Mistakes are caught on the server and shown next to the field:

- the amount must be at least 0.01 and have at most two decimals;
- the date cannot be in the future;
- a type name must be 2-40 characters and unique within your category, ignoring letter case;
- a tag name may only use letters, digits and single hyphens;
- in the filters, the start date must be on or before the end date.

![Validation errors](../screenshots/form-errors.png)

## Light and Dark Theme

The button in the navbar switches themes and keeps you on the same page. The choice is stored in a cookie for a year. Dark is the default.

![Light theme](../screenshots/month-light.png)
