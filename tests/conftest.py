"""Shared test setup.

Every test runs on the synthetic sample data in demo/ or on small hand-made
transactions, never on data/ (your real exports are not in the repo, and
GitHub's test machine doesn't have them).
"""

import csv
import io
import shutil
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.main import DatasetFiles, create_app
from logic.transaction import Transaction

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo"
SAMPLE_EXPORT = DEMO / "sample_export.csv"


def tx(day: str, amount: str, name: str, description: str = "") -> Transaction:
    """A transaction from short strings: tx("2026-11-03", "-40.00", "Lidl")."""
    return Transaction(date=date.fromisoformat(day), amount=Decimal(amount), name=name, description=description)


def export_with_extra_row(content: bytes, day: str, amount: str, name: str) -> bytes:
    """A copy of a bunq export with one more transaction, in bunq's exact format."""
    rows = list(csv.reader(io.StringIO(content.decode("utf-8"))))
    header, body = rows[0], rows[1:]
    extra = list(body[-1])
    extra[header.index("Date")] = day
    extra[header.index("Interest Date")] = day
    extra[header.index("Amount")] = amount
    extra[header.index("Name")] = name
    out = io.StringIO()
    csv.writer(out, quoting=csv.QUOTE_ALL, lineterminator="\n").writerows([header, *body, extra])
    return out.getvalue().encode("utf-8")


@pytest.fixture
def editable_files(tmp_path: Path) -> DatasetFiles:
    """A dataset that saves (like "My data"), built from a copy of the sample."""
    (tmp_path / "raw").mkdir()
    shutil.copy(SAMPLE_EXPORT, tmp_path / "raw" / "2026-11-30_12-00-00_bunq-sample.csv")
    shutil.copy(DEMO / "rules.json", tmp_path / "rules.json")
    return DatasetFiles(
        title="Editable copy",
        exports=tmp_path / "raw",
        rules=tmp_path / "rules.json",
        overrides=tmp_path / "overrides.csv",
        settings=tmp_path / "settings.json",
    )


@pytest.fixture
def client(editable_files: DatasetFiles) -> TestClient:
    sample = DatasetFiles(
        title="Sample account",
        exports=DEMO,
        rules=DEMO / "rules.json",
        balance=DEMO / "sample_balance.txt",
    )
    app = create_app({"sample": sample, "mine": editable_files}, ROOT / "web")
    return TestClient(app)
