"""The web API, end to end. "sample" is read-only like on the deployed site;
"mine" is an editable copy of the sample in a temporary folder."""

import json
from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook

from tests.conftest import SAMPLE_EXPORT, export_with_extra_row


def report(client, dataset="sample", **body):
    response = client.post(f"/api/{dataset}/report", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def is_consistent(rep) -> bool:
    months = rep["months"]
    total = Decimal(rep["money_out"])
    return (
        sum(Decimal(m["money_out"]) for m in months) == total
        and sum(Decimal(row["amount"]) for row in rep["out_by_category"]) == total
        and all(sum(Decimal(r["amount"]) for r in m["out_by_category"]) == Decimal(m["money_out"]) for m in months)
        and all(Decimal(m["left_over"]) == Decimal(m["income"]) - Decimal(m["money_out"]) for m in months)
        and sum(group["count"] for group in rep["review"]) == rep["count"] - rep["categorized"]
    )


def test_both_datasets_are_listed(client):
    datasets = client.get("/api/datasets").json()
    assert {(d["id"], d["editable"]) for d in datasets} == {("sample", False), ("mine", True)}


def test_sample_report_adds_up(client):
    rep = report(client)
    assert rep["count"] == 613
    assert rep["categorized"] == 460  # 75 % coverage, like the real data had
    assert len(rep["months"]) == 12
    assert is_consistent(rep)


def test_without_a_data_folder_only_the_read_only_sample_exists(tmp_path):
    """What a deployed site looks like: the repo has no data/, so "mine" must
    vanish and nothing can be saved or uploaded."""
    from fastapi.testclient import TestClient

    from api.main import DatasetFiles, create_app
    from tests.conftest import DEMO, ROOT

    missing = tmp_path / "data"
    app = create_app(
        {
            "sample": DatasetFiles("Sample account", DEMO, DEMO / "rules.json", balance=DEMO / "sample_balance.txt"),
            "mine": DatasetFiles("My account", missing / "raw", missing / "rules.json",
                                 overrides=missing / "overrides.csv", settings=missing / "settings.json"),
        },
        ROOT / "web",
    )
    deployed = TestClient(app)
    assert deployed.get("/api/datasets").json() == [{"id": "sample", "title": "Sample account", "editable": False}]
    assert deployed.post("/api/mine/report", json={}).status_code == 404
    assert deployed.post("/api/mine/upload", content=SAMPLE_EXPORT.read_bytes()).status_code == 404
    assert deployed.post("/api/sample/upload", content=SAMPLE_EXPORT.read_bytes()).status_code == 403
    assert not missing.exists()


def test_unknown_dataset_is_404(client):
    assert client.post("/api/nope/report", json={}).status_code == 404


def test_page_is_served(client):
    page = client.get("/")
    assert page.status_code == 200 and "<html" in page.text.lower()


# ---------- categorizing ----------

def first_group_change(rep, remember=True, category="Eating out"):
    group = rep["review"][0]
    return group, {"category": category, "keys": group["keys"], "remember": remember, "pattern": group["name"]}


def test_sample_applies_changes_in_memory_only(client):
    before = report(client)
    group, change = first_group_change(before)
    after = report(client, changes=[change])
    assert after["categorized"] == before["categorized"] + group["count"]
    assert after["rule_count"] == before["rule_count"] + 1
    assert after["money_out"] == before["money_out"]
    assert is_consistent(after)
    assert report(client)["categorized"] == before["categorized"]
    assert client.post("/api/sample/categorize", json=change).status_code == 403


def test_bad_category_is_refused(client):
    _, change = first_group_change(report(client), category="Grocerys")
    assert client.post("/api/sample/report", json={"changes": [change]}).status_code == 400


def test_remembered_choice_is_saved_as_a_rule_with_a_backup(client, editable_files):
    original = editable_files.rules.read_text(encoding="utf-8")
    before = report(client, "mine")
    group, change = first_group_change(before)
    assert client.post("/api/mine/categorize", json=change).status_code == 200

    rules = json.loads(editable_files.rules.read_text(encoding="utf-8"))
    assert rules[0]["pattern"] == group["name"].strip().lower()
    assert rules[0]["category"] == "Eating out"
    assert rules[0].get("direction") == "out"  # the sample's review groups are payments
    assert editable_files.rules.with_name("rules.backup.json").read_text(encoding="utf-8") == original
    after = report(client, "mine")
    assert after["categorized"] == before["categorized"] + group["count"]
    assert is_consistent(after)


def test_one_off_choice_is_saved_as_an_override(client, editable_files):
    original = editable_files.rules.read_text(encoding="utf-8")
    before = report(client, "mine")
    row = next(t for t in before["transactions"] if t["source"] == "rule")
    fix = {"category": "Other", "keys": [row["key"]], "remember": False, "pattern": row["name"]}
    assert client.post("/api/mine/categorize", json=fix).status_code == 200

    assert editable_files.rules.read_text(encoding="utf-8") == original
    assert editable_files.overrides.exists()
    after = report(client, "mine")
    same_merchant = [t for t in after["transactions"] if t["name"] == row["name"]]
    fixed = [t for t in same_merchant if t["source"] == "you"]
    assert len(fixed) == 1 and fixed[0]["category"] == "Other"


# ---------- balance check, Excel, settings ----------

def test_balance_check(client):
    good = client.post("/api/sample/balance-check", json={"balance": "5.117,42 €"}).json()
    assert good == {"difference": "0.00", "matches": True}
    off = client.post("/api/sample/balance-check", json={"balance": "5.000,00"}).json()
    assert off == {"difference": "117.42", "matches": False}
    assert client.post("/api/sample/balance-check", json={"balance": "lots"}).status_code == 400


def test_excel_has_one_row_per_transaction(client):
    response = client.post("/api/sample/excel", json={})
    assert response.status_code == 200
    sheet = load_workbook(BytesIO(response.content)).active
    assert sheet.max_row == 1 + 613
    assert [cell.value for cell in sheet[1]] == ["Date", "Amount", "Name", "Description", "Category", "Group"]


def test_income_cutoff_is_saved_for_mine_and_temporary_for_the_sample(client, editable_files):
    assert client.post("/api/mine/settings", json={"income_cutoff_day": 25}).status_code == 200
    assert json.loads(editable_files.settings.read_text(encoding="utf-8")) == {"income_cutoff_day": 25}
    assert report(client, "mine")["income_cutoff_day"] == 25
    assert client.post("/api/mine/settings", json={"income_cutoff_day": 32}).status_code == 422

    assert client.post("/api/sample/settings", json={"income_cutoff_day": 25}).status_code == 403
    shifted = report(client, income_cutoff_day=25)
    assert shifted["income_cutoff_day"] == 25 and is_consistent(shifted)
    assert report(client)["income_cutoff_day"] is None


# ---------- uploading a new export ----------

def upload(client, content: bytes, confirm=False):
    url = "/api/mine/upload" + ("?confirm=true" if confirm else "")
    return client.post(url, content=content, headers={"Content-Type": "text/csv"})


def test_upload_adds_a_newer_export(client, editable_files):
    newer = export_with_extra_row(SAMPLE_EXPORT.read_bytes(), "2026-12-01", "-1,23", "New Shop")
    response = upload(client, newer)
    assert response.status_code == 200
    assert response.json()["added"] == 1 and response.json()["saved"] is True
    rep = report(client, "mine")
    assert rep["count"] == 614 and rep["last_date"] == "2026-12-01"
    assert not list(editable_files.exports.glob("*.tmp"))


def test_upload_of_the_same_file_saves_nothing(client, editable_files):
    response = upload(client, SAMPLE_EXPORT.read_bytes())
    assert response.json()["saved"] is False
    assert len(list(editable_files.exports.glob("*.csv"))) == 1


def test_upload_refuses_files_that_are_not_bunq_exports(client):
    assert upload(client, b"hello,world\n1,2\n").status_code == 400
    assert upload(client, b"\xff\xfe\x00 not text").status_code == 400
    assert upload(client, b"x" * (10 * 1024 * 1024 + 1)).status_code == 413
    assert client.post("/api/sample/upload", content=SAMPLE_EXPORT.read_bytes()).status_code == 403


def test_upload_of_a_shorter_export_asks_first(client, editable_files):
    lines = SAMPLE_EXPORT.read_bytes().split(b"\n")
    shorter = b"\n".join([lines[0], *lines[-50:]])  # only the last weeks
    response = upload(client, shorter)
    assert response.status_code == 409
    assert "disappear" in response.json()["detail"]
    assert len(list(editable_files.exports.glob("*.csv"))) == 1
    assert upload(client, shorter, confirm=True).json()["saved"] is True
