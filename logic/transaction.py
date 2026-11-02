from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class Transaction:
    """One bank transaction, independent of which bank it came from."""

    date: date
    amount: Decimal  # negative = money out, positive = money in
    name: str
    description: str
