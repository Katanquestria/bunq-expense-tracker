"""Turn categorized transactions into the numbers the page shows.

Pure functions: no files, no web. Money stays Decimal and leaves as strings,
so the browser only formats numbers and never adds them up.

Spending counts only categorized spending. Money nobody has categorized yet is
reported separately, so one unknown big payment can't inflate the totals.
"""

from collections import Counter, defaultdict
from decimal import Decimal

from api.categorization import key_to_json
from logic.categories import CATEGORY_GROUPS, UNCATEGORIZED
from logic.transaction import Transaction

SPENDING = "Spending"


def is_spending(category: str) -> bool:
    return CATEGORY_GROUPS.get(category) == SPENDING


def total(amounts) -> Decimal:
    return sum(amounts, Decimal("0"))


def spending(pairs) -> Decimal:
    """Net spending: refunds reduce it."""
    return total(-t.amount for t, c in pairs if is_spending(c))


def uncategorized_out(pairs) -> Decimal:
    return total(-t.amount for t, c in pairs if c == UNCATEGORIZED and t.amount < 0)


def income(pairs) -> Decimal:
    return total(t.amount for t, c in pairs if c == "Income")


def money_out(pairs) -> Decimal:
    """Every euro that left the account, whatever its category."""
    return total(-t.amount for t, _ in pairs if t.amount < 0)


def next_month(month: str) -> str:
    year, number = map(int, month.split("-"))
    return f"{year + 1}-01" if number == 12 else f"{year}-{number + 1:02d}"


def income_month(t: Transaction, cutoff_day: int | None) -> str:
    """The month an income payment counts for. Income that arrives on or after
    the cut-off day is meant for the next month (e.g. support sent early)."""
    month = t.date.strftime("%Y-%m")
    if cutoff_day is not None and t.date.day >= cutoff_day:
        return next_month(month)
    return month


def spending_by_category(pairs) -> list[dict]:
    """Net spending per category, largest first."""
    sums = defaultdict(Decimal)
    for t, category in pairs:
        if is_spending(category):
            sums[category] -= t.amount
    rows = [{"category": c, "amount": str(a)} for c, a in sums.items() if a > 0]
    return sorted(rows, key=lambda row: Decimal(row["amount"]), reverse=True)


def monthly_overview(pairs, cutoff_day: int | None) -> list[dict]:
    """Totals and category breakdown for every month, oldest first.

    Everything is counted in the month it happened, except Income: that counts
    for the month it's meant for (see income_month). Left over = that income
    minus all money out; money in that isn't Income (transfers, paybacks,
    refunds) is left out on purpose."""
    by_month = defaultdict(list)
    counted_income = defaultdict(Decimal)  # by the month it counts for
    arrived_early = defaultdict(Decimal)   # counted here, arrived the month before
    moved_on = defaultdict(Decimal)        # arrived here, counted next month
    for t, category in pairs:
        month = t.date.strftime("%Y-%m")
        by_month[month].append((t, category))
        if category == "Income":
            target = income_month(t, cutoff_day)
            counted_income[target] += t.amount
            if target != month:
                arrived_early[target] += t.amount
                moved_on[month] += t.amount
    return [
        {
            "month": month,
            "count": len(by_month[month]),
            "spending": str(spending(by_month[month])),
            "uncategorized_out": str(uncategorized_out(by_month[month])),
            "income": str(counted_income[month]),
            "income_arrived_early": str(arrived_early[month]),
            "income_moved_on": str(moved_on[month]),
            "left_over": str(counted_income[month] - money_out(by_month[month])),
            "spending_by_category": spending_by_category(by_month[month]),
        }
        for month in sorted(by_month)
    ]


def long_tail(pairs, limit: int) -> list[dict]:
    """The most frequent names no rule covers."""
    counts = Counter()
    sums = defaultdict(Decimal)
    for t, category in pairs:
        if category == UNCATEGORIZED:
            counts[t.name] += 1
            sums[t.name] += t.amount
    return [
        {"name": name, "count": count, "amount": str(sums[name])}
        for name, count in counts.most_common(limit)
    ]


def review_groups(transactions, categories, keys) -> list[dict]:
    """Uncategorized transactions grouped by merchant, most frequent and largest first."""
    groups = defaultdict(list)
    for t, category, key in zip(transactions, categories, keys, strict=True):
        if category == UNCATEGORIZED:
            groups[t.name.strip().lower()].append((t, key))
    rows = []
    for items in groups.values():
        amount = total(t.amount for t, _ in items)
        rows.append({
            "name": items[0][0].name,
            "count": len(items),
            "amount": str(amount),
            "keys": [key_to_json(key) for _, key in items],
        })
    return sorted(rows, key=lambda r: (-r["count"], -abs(Decimal(r["amount"]))))


def transaction_rows(transactions, categories, keys, sources) -> list[dict]:
    """Newest first, the way a bank app lists them."""
    rows = [
        {
            "key": key_to_json(key),
            "date": t.date.isoformat(),
            "amount": str(t.amount),
            "name": t.name,
            "description": t.description,
            "category": category,
            "source": source,
        }
        for t, category, key, source in zip(transactions, categories, keys, sources, strict=True)
    ]
    return rows[::-1]


def build_report(
    transactions: list[Transaction],
    categories: list[str],
    keys: list[tuple],
    sources: list[str],
    income_cutoff_day: int | None = None,
) -> dict:
    pairs = list(zip(transactions, categories, strict=True))
    months = monthly_overview(pairs, income_cutoff_day)
    categorized = sum(1 for c in categories if c != UNCATEGORIZED)
    return {
        "count": len(transactions),
        "categorized": categorized,
        "coverage": categorized / len(transactions) if transactions else None,
        "first_date": transactions[0].date.isoformat() if transactions else None,
        "last_date": transactions[-1].date.isoformat() if transactions else None,
        "left_over": str(total(Decimal(m["left_over"]) for m in months)),
        "spending": str(spending(pairs)),
        "uncategorized_out": str(uncategorized_out(pairs)),
        "income": str(income(pairs)),
        "spending_by_category": spending_by_category(pairs),
        "months": months,
        "income_cutoff_day": income_cutoff_day,
        "long_tail": long_tail(pairs, limit=8),
        "review": review_groups(transactions, categories, keys),
        "categories": list(CATEGORY_GROUPS),
        "groups": CATEGORY_GROUPS,
        "transactions": transaction_rows(transactions, categories, keys, sources),
    }
