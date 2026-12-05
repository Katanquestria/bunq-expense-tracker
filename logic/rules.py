import json
from dataclasses import dataclass
from pathlib import Path

from logic.categories import CATEGORY_GROUPS


@dataclass(frozen=True)
class Rule:
    pattern: str
    category: str
    direction: str | None = None  # "in", "out", or None for both


def load_rules(path: Path) -> list[Rule]:
    """Read rules from a JSON file. Raise ValueError if any rule is invalid."""
    rules = []
    with open(path, encoding="utf-8") as file:
        data = json.load(file)

    for row in data:
        if row["pattern"].strip() == "":
            raise ValueError(f"Empty pattern: {row!r}")
        if row["category"] not in CATEGORY_GROUPS:
            raise ValueError(f"Unknown category: {row!r}")
        if row.get("direction") not in ("in", "out", None):
            raise ValueError(f"Invalid direction: {row!r}")

        rules.append(
            Rule(
                pattern=row["pattern"],
                category=row["category"],
                direction=row.get("direction"),
            )
        )
    return rules


def save_rules(rules: list[Rule], path: Path) -> None:
    """Write rules to JSON in the same format load_rules reads.

    Writes to a temporary file first and then swaps it in, so a crash halfway
    can never leave a half-written rules file behind.
    """
    data = []
    for rule in rules:
        entry = {"pattern": rule.pattern, "category": rule.category}
        if rule.direction is not None:
            entry["direction"] = rule.direction
        data.append(entry)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)
