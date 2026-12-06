"""Web server for the expense tracker.

Run from the project root:  uvicorn api.main:app --reload
Then open http://127.0.0.1:8000

Two datasets:
- "sample": synthetic data in demo/, the only one a deployed site has. Read-only:
  categorizing on the page works, but the changes live only in that page.
- "mine": your real exports in data/. Categorizing saves to data/rules.json and
  data/overrides.csv. data/ is gitignored, so it never ends up online.
"""

import csv
import json
import shutil
import tempfile
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from api.categorization import Change, apply_change, categorize_all, change_from_json
from api.report import build_report
from logic.balance import balance_difference
from logic.bunq_reader import parse_amount, read_bunq_csv
from logic.excel_writer import write_excel
from logic.identity import transaction_keys
from logic.labels import load_labels, save_labels
from logic.rules import Rule, load_rules, save_rules
from logic.transaction import Transaction

ROOT = Path(__file__).resolve().parent.parent
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # a year of bunq transactions is well under 1 MB
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@dataclass(frozen=True)
class DatasetFiles:
    title: str
    exports: Path                  # folder with bunq CSV exports; the newest one is used
    rules: Path
    balance: Path | None = None    # the balance the bank app shows, if known
    overrides: Path | None = None  # per-transaction choices; None means read-only
    settings: Path | None = None   # e.g. the income cut-off day; None means read-only


@dataclass(frozen=True)
class Dataset:
    transactions: list[Transaction]
    keys: list[tuple]
    rules: list[Rule]
    overrides: dict[tuple, str]
    app_balance: Decimal | None
    income_cutoff_day: int | None


class BalanceCheck(BaseModel):
    balance: str


CutoffDay = Field(default=None, ge=1, le=31)


class ReportRequest(BaseModel):
    # Unsaved choices made on a read-only dataset (the demo). Ignored for
    # datasets that save, because their choices are already in the files.
    changes: list[dict] = []
    income_cutoff_day: int | None = CutoffDay


class Settings(BaseModel):
    income_cutoff_day: int | None = CutoffDay


def newest_export(folder: Path) -> Path | None:
    """bunq file names start with a timestamp, so the last name alphabetically is the newest."""
    files = sorted(folder.glob("*.csv"))
    return files[-1] if files else None


def is_available(files: DatasetFiles) -> bool:
    return newest_export(files.exports) is not None and files.rules.exists()


def load_overrides(path: Path | None) -> dict[tuple, str]:
    if path is None or not path.exists():
        return {}
    return load_labels(path)


def load_settings(path: Path | None) -> Settings:
    if path is None or not path.exists():
        return Settings()
    return Settings.model_validate(json.loads(path.read_text(encoding="utf-8")))


def save_settings(settings: Settings, path: Path) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(settings.model_dump_json(indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def load_dataset(files: DatasetFiles) -> Dataset:
    """Read everything fresh on every request, so a new export or a hand-edited
    rules file shows up without restarting the server."""
    transactions = read_bunq_csv(newest_export(files.exports))
    balance = None
    if files.balance is not None:
        balance = parse_amount(files.balance.read_text(encoding="utf-8").strip())
    return Dataset(
        transactions=transactions,
        keys=transaction_keys(transactions),
        rules=load_rules(files.rules),
        overrides=load_overrides(files.overrides),
        app_balance=balance,
        income_cutoff_day=load_settings(files.settings).income_cutoff_day,
    )


def parse_changes(raw: list[dict]) -> list[Change]:
    try:
        return [change_from_json(item) for item in raw]
    except (ValueError, TypeError, InvalidOperation) as error:
        raise HTTPException(status_code=400, detail=str(error))


def with_changes(dataset: Dataset, changes: list[Change]) -> tuple[list[Rule], dict[tuple, str]]:
    rules, overrides = dataset.rules, dataset.overrides
    for change in changes:
        rules, overrides = apply_change(rules, overrides, change)
    return rules, overrides


def save_change(files: DatasetFiles, dataset: Dataset, change: Change) -> None:
    """Persist one choice. The first time, keep a copy of the original rules."""
    backup = files.rules.with_name("rules.backup.json")
    if not backup.exists():
        shutil.copyfile(files.rules, backup)
    rules, overrides = apply_change(dataset.rules, dataset.overrides, change)
    if rules != dataset.rules:
        save_rules(rules, files.rules)
    if overrides != dataset.overrides:
        save_labels(overrides, files.overrides)


def read_export_bytes(content: bytes) -> list[Transaction]:
    """Read an uploaded file with the same reader as the files on disk.
    Anything it can't read isn't a bunq export."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "upload.csv"
        path.write_bytes(content)
        try:
            transactions = read_bunq_csv(path)
        except (KeyError, ValueError, TypeError, AttributeError, ArithmeticError, csv.Error):
            transactions = []
    if not transactions:
        raise HTTPException(status_code=400, detail="That doesn't look like a bunq CSV export.")
    return transactions


def date_range(transactions: list[Transaction]) -> tuple[date, date]:
    dates = [t.date for t in transactions]
    return min(dates), max(dates)


def shorter_range_warning(current: list[Transaction], new: list[Transaction]) -> str | None:
    """Only the newest export is shown, so a file covering less time would hide months."""
    old_first, old_last = date_range(current)
    new_first, new_last = date_range(new)
    if new_first <= old_first and new_last >= old_last:
        return None
    return (
        f"This file covers {new_first:%d.%m.%Y} – {new_last:%d.%m.%Y}, but the current one covers "
        f"{old_first:%d.%m.%Y} – {old_last:%d.%m.%Y}. Only the newest file is shown, "
        "so transactions outside the new range would disappear from the page."
    )


def save_export(content: bytes, folder: Path, now: datetime) -> Path:
    """Name it the way bunq does (timestamp first), so it sorts as the newest."""
    path = folder / f"{now:%Y-%m-%d_%H-%M-%S}_bunq-upload.csv"
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(content)
    temporary.replace(path)
    return path


def parse_typed_balance(text: str) -> Decimal:
    """Accept what a person types: '1.234,56', '1234,56', with or without € and spaces."""
    cleaned = text.replace("€", "").replace(" ", "").strip()
    try:
        return parse_amount(cleaned)
    except (ValueError, InvalidOperation):
        raise HTTPException(status_code=400, detail="Write the balance like 1.234,56")


def excel_bytes(transactions: list[Transaction], categories: list[str]) -> bytes:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "expenses.xlsx"
        write_excel(transactions, categories, path)
        return path.read_bytes()


def create_app(datasets: dict[str, DatasetFiles], web_dir: Path) -> FastAPI:
    app = FastAPI(title="Expense Tracker")

    def files_for(dataset_id: str) -> DatasetFiles:
        files = datasets.get(dataset_id)
        if files is None or not is_available(files):
            raise HTTPException(status_code=404, detail="Unknown dataset")
        return files

    @app.get("/api/datasets")
    def list_datasets() -> list[dict]:
        return [
            {"id": dataset_id, "title": files.title, "editable": files.overrides is not None}
            for dataset_id, files in datasets.items()
            if is_available(files)
        ]

    @app.post("/api/{dataset_id}/report")
    def report(dataset_id: str, body: ReportRequest) -> dict:
        files = files_for(dataset_id)
        dataset = load_dataset(files)
        editable = files.overrides is not None
        changes = [] if editable else parse_changes(body.changes)
        cutoff_day = dataset.income_cutoff_day if editable else body.income_cutoff_day
        rules, overrides = with_changes(dataset, changes)
        categories, sources = categorize_all(dataset.transactions, dataset.keys, rules, overrides)
        balance = str(dataset.app_balance) if dataset.app_balance is not None else None
        report = build_report(dataset.transactions, categories, dataset.keys, sources, cutoff_day)
        return report | {
            "dataset": dataset_id,
            "title": files.title,
            "editable": editable,
            "rule_count": len(rules),
            "app_balance": balance,
        }

    @app.post("/api/{dataset_id}/categorize")
    def categorize_transactions(dataset_id: str, body: dict) -> dict:
        files = files_for(dataset_id)
        if files.overrides is None:
            raise HTTPException(status_code=403, detail="This dataset is read-only")
        change = parse_changes([body])[0]
        save_change(files, load_dataset(files), change)
        return {"saved": True}

    @app.post("/api/{dataset_id}/settings")
    def update_settings(dataset_id: str, body: Settings) -> dict:
        files = files_for(dataset_id)
        if files.settings is None:
            raise HTTPException(status_code=403, detail="This dataset is read-only")
        save_settings(body, files.settings)
        return {"saved": True}

    @app.post("/api/{dataset_id}/upload")
    async def upload_export(dataset_id: str, request: Request, confirm: bool = False) -> dict:
        """The raw CSV is the request body. Returns 409 with an explanation if the
        file covers less time than the current one, unless confirm=true."""
        files = files_for(dataset_id)
        if files.overrides is None:
            raise HTTPException(status_code=403, detail="This dataset is read-only")
        content = await request.body()
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="That file is too big for a bunq export.")
        new = read_export_bytes(content)
        current = load_dataset(files).transactions
        new_keys = set(transaction_keys(new)) - set(transaction_keys(current))
        first, last = date_range(new)
        summary = {"count": len(new), "added": len(new_keys), "first_date": first.isoformat(), "last_date": last.isoformat()}
        if not new_keys and len(new) == len(current):
            return summary | {"saved": False}
        warning = shorter_range_warning(current, new)
        if warning and not confirm:
            raise HTTPException(status_code=409, detail=warning)
        save_export(content, files.exports, datetime.now())
        return summary | {"saved": True}

    @app.post("/api/{dataset_id}/balance-check")
    def balance_check(dataset_id: str, body: BalanceCheck) -> dict:
        dataset = load_dataset(files_for(dataset_id))
        difference = balance_difference(dataset.transactions, parse_typed_balance(body.balance))
        return {"difference": str(difference), "matches": difference == 0}

    @app.post("/api/{dataset_id}/excel")
    def excel(dataset_id: str, body: ReportRequest) -> Response:
        dataset = load_dataset(files_for(dataset_id))
        rules, overrides = with_changes(dataset, parse_changes(body.changes))
        categories, _ = categorize_all(dataset.transactions, dataset.keys, rules, overrides)
        return Response(
            content=excel_bytes(dataset.transactions, categories),
            media_type=XLSX_TYPE,
            headers={"Content-Disposition": f'attachment; filename="{dataset_id}-expenses.xlsx"'},
        )

    app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")
    return app


app = create_app(
    {
        "sample": DatasetFiles(
            title="Sample account",
            exports=ROOT / "demo",
            rules=ROOT / "demo" / "rules.json",
            balance=ROOT / "demo" / "sample_balance.txt",
        ),
        "mine": DatasetFiles(
            title="My account",
            exports=ROOT / "data" / "raw",
            rules=ROOT / "data" / "rules.json",
            overrides=ROOT / "data" / "overrides.csv",
            settings=ROOT / "data" / "settings.json",
        ),
    },
    web_dir=ROOT / "web",
)
