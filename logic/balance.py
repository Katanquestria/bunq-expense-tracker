from decimal import Decimal

from logic.transaction import Transaction


def balance_difference(transactions: list[Transaction], app_balance: Decimal) -> Decimal:
    """Return (sum of all amounts) - app_balance. Zero means everything matches."""
    return sum(t.amount for t in transactions) - app_balance