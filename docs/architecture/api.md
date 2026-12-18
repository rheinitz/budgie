# REST API

[Docs home](../README.md) · [Architecture Overview](overview.md)

The versioned API is available at `/api/v1/`. Its public
[Swagger UI](https://budgie.site/api/v1/docs/) and schema at
`/api/v1/schema/` describe the endpoints. On a local development stack, use
<http://127.0.0.1:8080/api/v1/docs/>.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/` | API root with endpoint links |
| GET | `/api/v1/types/`, `/api/v1/types/<id>/` | Read your types; list accepts `category` |
| GET | `/api/v1/tags/`, `/api/v1/tags/<id>/` | Read your tags |
| GET, POST | `/api/v1/transactions/` | List or create transactions |
| GET, PUT, PATCH, DELETE | `/api/v1/transactions/<id>/` | Read, replace, update or delete a transaction |
| GET | `/api/v1/summary/<year>/<month>/` | Monthly totals and links to adjacent months |
| POST, DELETE | `/api/v1/auth/token/` | Obtain or revoke your token |
| GET | `/api/v1/schema/`, `/api/v1/docs/` | Public OpenAPI schema and Swagger UI |

## Authentication and access

Use the browser session or send `Authorization: Token <token>`. Session writes
require a CSRF token; token-authenticated requests do not. To obtain a token,
POST an email and password to `/api/v1/auth/token/`. The same token is returned
until it is revoked with DELETE on that endpoint. Treat the token like a
password: don't commit it, put it in a URL, or share it. Tokens do not expire
automatically and changing a password does not revoke them.

Each protected request is authenticated, checked against the user's model
permissions, and scoped to the user's own records. A foreign record returns
404; a foreign type or tag in a transaction returns 400.

| Role | Read budget data | Write transactions |
| --- | --- | --- |
| Members | Own records | Yes |
| Read-only members | Own records | No |
| Support | No | No |
| Auditors | Own records | No |

Permissions from multiple groups are combined. Staff can have broader admin
access, but API budget querysets remain owner-scoped. Schema and Swagger are
public; other API endpoints require authentication.

To obtain a token in Swagger, open `POST /api/v1/auth/token/`, select **Try
it out**, enter the account's email and password, and execute the request. Copy
the returned token, select **Authorize**, and enter `Token` followed by a
space and the token in the `tokenAuth` field. Swagger displays request bodies
and tokens, so don't share its output. Revoke the token when finished.

For example, using a local test account and a token obtained from the token
endpoint or Swagger:

```bash
export BUDGIE_TOKEN='replace-with-your-token'
curl -sS http://127.0.0.1:8080/api/v1/transactions/ \
  -H "Authorization: Token $BUDGIE_TOKEN"
curl -sS http://127.0.0.1:8080/api/v1/summary/2026/12/ \
  -H "Authorization: Token $BUDGIE_TOKEN"
curl -sS -X DELETE http://127.0.0.1:8080/api/v1/auth/token/ \
  -H "Authorization: Token $BUDGIE_TOKEN"
unset BUDGIE_TOKEN
```

Replace the example token and month. Avoid putting real credentials or tokens
in shell history; use HTTPS for production requests.

## Transactions and summaries

The transaction list returns `count`, `next`, `previous` and `results`.
`page_size` defaults to 20 and is capped at 100; use `page` to navigate.
Type and tag lists are not paginated.

Transaction list parameters are `q` (description or type name), `category`,
`tag` (your tag ID), `start`, `end` (ISO dates) and `sort` (`-date`, `date`,
`-amount`, `amount`). Invalid filters return 400.

Money is returned as decimal strings, for example:

```json
{
  "id": 42,
  "url": "https://budgie.site/api/v1/transactions/42/",
  "date": "2026-12-18",
  "amount": "42.50",
  "description": "Market",
  "type": 7,
  "type_name": "Groceries",
  "category": "expense",
  "tags": [3],
  "created_at": "2026-12-18T09:15:02Z",
  "updated_at": "2026-12-18T09:15:02Z"
}
```

Summaries return `year`, `month`, `count`, `income`, `expenses`, `savings`,
`investments`, `net`, `savings_rate`, `previous` and `next`. The rate is a
one-decimal string or `null` when income is zero. Adjacent links are `null` at
the limits of supported dates.

## Errors and throttling

Validation errors return 400 with field names and messages; other errors
usually have a `detail` field. Authentication failures return 401, missing
permissions or CSRF failures 403, missing or foreign records 404, unsupported
methods 405, and throttled requests 429 with `Retry-After`.

Default limits are 30 anonymous requests per minute and 120 authenticated
requests per minute; token requests additionally use a 5-per-minute scope.
Counters use each worker's local memory, so limits are approximate rather than
shared across workers. nginx also rate-limits the HTML authentication routes.
