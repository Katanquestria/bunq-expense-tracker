from pathlib import Path

from openpyxl import Workbook

from logic.categories import CATEGORY_GROUPS
from logic.transaction import Transaction


def write_excel(transactions: list[Transaction], categories: list[str], path: Path) -> None:
    """Write one row per transaction: Date, Amount, Name, Description, Category, Group"""
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.append(["Date", "Amount", "Name", "Description", "Category", "Group"])
    for t, category in zip(transactions, categories, strict=True):
        sheet.append([
            t.date,
            t.amount,
            t.name,
            t.description,
            category,
            CATEGORY_GROUPS.get(category)
        ])
    workbook.save(path)
