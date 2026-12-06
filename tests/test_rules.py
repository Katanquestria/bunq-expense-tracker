"""Rules, categorizing, labels and the evaluation metrics."""

import json
from datetime import date

import pytest

from logic.categories import CATEGORY_GROUPS, UNCATEGORIZED
from logic.categorizer import categorize
from logic.evaluation import evaluate
from logic.labels import load_labels, pick_sample, save_labels
from logic.rules import Rule, load_rules, save_rules
from tests.conftest import DEMO, tx


def test_first_matching_rule_wins():
    rules = [Rule("lidl", "Groceries"), Rule("li", "Shopping")]
    assert categorize(tx("2026-11-03", "-40.00", "LIDL Dienstleistung"), rules) == "Groceries"


def test_pattern_is_a_case_insensitive_part_of_the_name():
    rules = [Rule("rewe", "Groceries")]
    assert categorize(tx("2026-11-03", "-12.00", "REWE Markt GmbH"), rules) == "Groceries"
    assert categorize(tx("2026-11-03", "-12.00", "Edeka"), rules) == UNCATEGORIZED


def test_direction_limits_a_rule():
    rules = [Rule("anna", "Other", "out"), Rule("anna", "Transfers (people)", "in")]
    assert categorize(tx("2026-11-03", "-15.00", "Anna Muster"), rules) == "Other"
    assert categorize(tx("2026-11-04", "15.00", "Anna Muster"), rules) == "Transfers (people)"


def test_a_one_direction_rule_ignores_the_other_direction():
    assert categorize(tx("2026-11-03", "-15.00", "Anna Muster"), [Rule("anna", "Income", "in")]) == UNCATEGORIZED
    assert categorize(tx("2026-11-04", "15.00", "Anna Muster"), [Rule("anna", "Other", "out")]) == UNCATEGORIZED


def test_rules_survive_saving_and_loading(tmp_path):
    rules = [Rule("café", "Eating out"), Rule("job", "Income", "in")]
    save_rules(rules, tmp_path / "rules.json")
    assert load_rules(tmp_path / "rules.json") == rules
    assert not (tmp_path / "rules.tmp").exists()


@pytest.mark.parametrize(
    "row",
    [
        {"pattern": "", "category": "Groceries"},
        {"pattern": "lidl", "category": "Grocerys"},
        {"pattern": "lidl", "category": "Groceries", "direction": "sideways"},
    ],
)
def test_invalid_rules_are_refused(tmp_path, row):
    path = tmp_path / "rules.json"
    path.write_text(json.dumps([row]), encoding="utf-8")
    with pytest.raises(ValueError):
        load_rules(path)


def test_sample_rules_are_valid():
    assert len(load_rules(DEMO / "rules.json")) == 21


def test_labels_survive_saving_and_loading(tmp_path):
    labels = {(date(2026, 11, 3), tx("2026-11-03", "-40.00", "Lidl").amount, "Lidl", "Card, \"quoted\"", 1): "Groceries"}
    save_labels(labels, tmp_path / "labels.csv")
    assert load_labels(tmp_path / "labels.csv") == labels


def test_labels_with_an_unknown_category_are_refused(tmp_path):
    path = tmp_path / "labels.csv"
    path.write_text("Date,Amount,Name,Description,Occurrence,Category\n2026-11-03,-1.00,X,,1,Nope\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_labels(path)


def test_sample_is_repeatable_and_respects_the_cutoff():
    keys = [(date(2026, 11, day), None, "x", "", 1) for day in range(1, 31)]
    first = pick_sample(keys, date(2026, 11, 20), 5, seed=42)
    assert first == pick_sample(keys, date(2026, 11, 20), 5, seed=42)
    assert all(key[0] <= date(2026, 11, 20) for key in first)


def test_evaluation_counts_uncategorized_as_unanswered_not_wrong():
    predictions = ["Groceries", "Eating out", UNCATEGORIZED, "Rent"]
    truths = ["Groceries", "Groceries", "Shopping", "Rent"]
    result = evaluate(predictions, truths)
    assert (result.total, result.answered, result.correct) == (4, 3, 2)
    assert result.mistakes == (1,)
    assert result.coverage == 0.75
    assert result.precision == pytest.approx(2 / 3)
    assert result.accuracy == 0.5


def test_evaluation_of_nothing_returns_none_instead_of_dividing_by_zero():
    result = evaluate([], [])
    assert result.coverage is None and result.precision is None and result.accuracy is None


def test_every_category_has_a_group():
    assert set(CATEGORY_GROUPS.values()) == {"Spending", "Not spending"}
