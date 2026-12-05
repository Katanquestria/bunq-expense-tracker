import csv
import random
from datetime import date
from decimal import Decimal
from pathlib import Path

from logic.categories import CATEGORY_GROUPS


def save_labels(labels: dict[tuple, str], path: Path) -> None:
    """Write {key: category} to a CSV file with a header row."""
    header = ["Date", "Amount", "Name", "Description", "Occurrence", "Category"]
    with open(path, "w", newline="", encoding="utf-8") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(header)
        for key, category in labels.items():
            writer.writerow(key + (category,))


def load_labels(path: Path) -> dict[tuple, str]:
    """Read a labels CSV back into {key: category}, with the same types the keys had."""
    labels = {}
    with open(path, encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        for row in reader:
            if row["Category"] not in CATEGORY_GROUPS:
                raise ValueError(f"Unknown category: {row!r}")
            key = (
                date.fromisoformat(row["Date"]),
                Decimal(row["Amount"]),
                row["Name"],
                row["Description"],
                int(row["Occurrence"]),
            )
            labels[key] = row["Category"]
    return labels


def pick_sample(keys: list[tuple], cutoff: date, size: int, seed: int) -> list[tuple]:
    """Return `size` random keys dated on or before `cutoff`, the same ones on every run."""
    valid_keys = [key for key in keys if key[0] <= cutoff]
    return random.Random(seed).sample(valid_keys, size)
