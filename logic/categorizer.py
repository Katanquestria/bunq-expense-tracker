from logic.categories import UNCATEGORIZED
from logic.rules import Rule
from logic.transaction import Transaction


def matches(transaction: Transaction, rule: Rule) -> bool:
    """Return True if this rule applies to the given transaction."""
    if rule.pattern.lower() not in transaction.name.lower():
        return False
    if rule.direction == "in" and transaction.amount <= 0:
        return False
    if rule.direction == "out" and transaction.amount >= 0:
        return False
    return True


def categorize(transaction: Transaction, rules: list[Rule]) -> str:
    """Return the category of the first matching rule, or UNCATEGORIZED."""
    for rule in rules:
        if matches(transaction, rule):
            return rule.category
    return UNCATEGORIZED
