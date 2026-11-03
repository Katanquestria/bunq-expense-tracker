from logic.transaction import Transaction


def transaction_keys(transactions: list[Transaction]) -> list[tuple]:
    """Return one unique, stable key per transaction, in the same order."""
    counts = {}
    keys = []
    for t in transactions:
        base = (t.date, t.amount, t.name, t.description)
        counts[base] = counts.get(base, 0) + 1
        keys.append(
            base + (counts[base],)
        )
    return keys
