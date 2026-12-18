import csv
from typing import TextIO

from apps.transactions.querysets import TransactionQuerySet

HEADER = ["date", "category", "type", "amount", "description", "tags"]

# Spreadsheets run cells that start with these as formulas.
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value: object) -> str:
    """Return the value as text that spreadsheets show instead of evaluating."""
    text = str(value)
    if text.startswith(FORMULA_PREFIXES):
        return f"'{text}"
    return text


def write_transactions_csv(queryset: TransactionQuerySet, stream: TextIO) -> int:
    """Write the transactions as CSV to the stream and return the row count."""
    writer = csv.writer(stream)
    writer.writerow(HEADER)
    count = 0
    # Chunks keep memory use flat for large exports; prefetching works per chunk.
    for transaction in queryset.with_related().iterator(chunk_size=2000):
        writer.writerow([
            transaction.date.isoformat(),
            safe_cell(transaction.type.get_category_display()),
            safe_cell(transaction.type.name),
            f"{transaction.amount:.2f}",
            safe_cell(transaction.description),
            safe_cell(", ".join(tag.name for tag in transaction.tags.all())),
        ])
        count += 1
    return count
