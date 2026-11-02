import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

from logic.transaction import Transaction

def parse_amount(text: str) -> Decimal:
    """Convert a bunq amount like '1.000,00' into a Decimal."""
    if text.count(",") != 1:
        raise ValueError(f"Unexpected amount format: {text!r}")
    newtext = text.replace(".", "")
    newtext = newtext.replace(",", ".")
    return Decimal(newtext)


def read_bunq_csv(path: Path) -> list[Transaction]:
    """Read a bunq CSV export into Transactions, in the order they appear in the file."""
    transactions = []
    with open(path, encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            transactions.append(
                Transaction(
                    date=date.fromisoformat(row["Date"]),
                    amount=parse_amount(row["Amount"]),
                    name=row["Name"],
                    description=row["Description"],
                )
            )
    return transactions