"""Categorizing by hand: turn a person's choice into a rule or a per-transaction override.

Pure functions: they take rules and overrides and return new ones. Whether the
result is saved to disk (your data) or only used for one page view (the demo)
is decided by the caller.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from logic.categories import CATEGORY_GROUPS, UNCATEGORIZED
from logic.categorizer import categorize
from logic.rules import Rule
from logic.transaction import Transaction


@dataclass(frozen=True)
class Change:
    category: str
    keys: tuple[tuple, ...]  # the transactions the person clicked
    remember: bool           # True: add a rule for the merchant; False: only these transactions
    pattern: str             # the merchant name, used as the rule pattern


def key_to_json(key: tuple) -> list:
    day, amount, name, description, occurrence = key
    return [day.isoformat(), str(amount), name, description, occurrence]


def key_from_json(data: list) -> tuple:
    day, amount, name, description, occurrence = data
    return (date.fromisoformat(day), Decimal(amount), name, description, int(occurrence))


def change_from_json(data: dict) -> Change:
    """Validate a change sent by the page. Raises ValueError on anything off."""
    category = data.get("category")
    if category not in CATEGORY_GROUPS:
        raise ValueError(f"Unknown category: {category!r}")
    pattern = str(data.get("pattern", "")).strip().lower()
    remember = bool(data.get("remember"))
    if remember and not pattern:
        raise ValueError("A rule needs a merchant name")
    keys = tuple(key_from_json(k) for k in data.get("keys", []))
    if not keys and not remember:
        raise ValueError("No transactions selected")
    return Change(category=category, keys=keys, remember=remember, pattern=pattern)


def direction_of(keys: tuple[tuple, ...]) -> str | None:
    """'out' if every clicked payment went out, 'in' if every one came in.
    A rule then only catches that direction, so e.g. paying someone back can't
    turn the money they send you into the same category."""
    amounts = [key[1] for key in keys]
    if amounts and all(a < 0 for a in amounts):
        return "out"
    if amounts and all(a > 0 for a in amounts):
        return "in"
    return None


def apply_change(rules: list[Rule], overrides: dict[tuple, str], change: Change) -> tuple[list[Rule], dict[tuple, str]]:
    """Return new rules and overrides with the change applied.

    A remembered choice becomes a rule at the top of the list, so it wins over
    older, more general rules (first match wins). It only applies in the
    direction of the clicked payments (see direction_of). An older rule with
    the same pattern and direction is replaced, and overrides for the clicked
    transactions are dropped so the new rule is what you see.
    """
    overrides = dict(overrides)
    if change.remember:
        direction = direction_of(change.keys)
        kept = [r for r in rules if not (r.pattern.lower() == change.pattern and r.direction == direction)]
        rules = [Rule(pattern=change.pattern, category=change.category, direction=direction)] + kept
        for key in change.keys:
            overrides.pop(key, None)
    else:
        for key in change.keys:
            overrides[key] = change.category
    return rules, overrides


def categorize_all(
    transactions: list[Transaction], keys: list[tuple], rules: list[Rule], overrides: dict[tuple, str]
) -> tuple[list[str], list[str]]:
    """Category and its source for every transaction: your override first, then the rules."""
    categories, sources = [], []
    for t, key in zip(transactions, keys, strict=True):
        if key in overrides:
            categories.append(overrides[key])
            sources.append("you")
        else:
            category = categorize(t, rules)
            categories.append(category)
            sources.append("rule" if category != UNCATEGORIZED else "none")
    return categories, sources
