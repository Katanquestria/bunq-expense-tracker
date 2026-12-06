"""The numbers the page shows: money out, refunds, left over, income cut-off,
and categorizing by hand (rules vs per-transaction overrides)."""

from decimal import Decimal

from api.categorization import Change, apply_change, categorize_all, direction_of
from api.report import build_report
from logic.identity import transaction_keys
from logic.rules import Rule
from tests.conftest import tx


def report_for(transactions, categories, cutoff_day=None):
    keys = transaction_keys(transactions)
    return build_report(transactions, categories, keys, ["rule"] * len(transactions), cutoff_day)


def only_month(report):
    assert len(report["months"]) == 1
    return report["months"][0]


SALARY = tx("2026-11-01", "1000.00", "Employer")
GROCERIES = tx("2026-11-03", "-40.00", "Lidl")


def test_left_over_is_income_minus_money_out():
    month = only_month(report_for([SALARY, GROCERIES], ["Income", "Groceries"]))
    assert month["money_out"] == "40.00"
    assert month["left_over"] == "960.00"


def test_a_refunded_purchase_costs_nothing():
    purchase = tx("2026-11-05", "-5.00", "Lidl")
    refund = tx("2026-11-06", "5.00", "Lidl", "Refund")
    month = only_month(report_for([SALARY, GROCERIES, purchase, refund], ["Income", "Groceries", "Groceries", "Groceries"]))
    assert month["money_out"] == "40.00"
    assert month["left_over"] == "960.00"


def test_money_in_that_is_not_income_or_a_refund_is_ignored():
    for category in ("Transfers (other)", "Transfers (people)", "Uncategorized"):
        extra = tx("2026-11-07", "200.00", "Somebody")
        month = only_month(report_for([SALARY, GROCERIES, extra], ["Income", "Groceries", category]))
        assert month["money_out"] == "40.00", category
        assert month["income"] == "1000.00", category


def test_category_groups_add_up_to_money_out_even_with_a_late_refund():
    transactions = [
        tx("2026-10-30", "-25.00", "Shop"),
        tx("2026-11-02", "25.00", "Shop", "Refund"),
        tx("2026-11-03", "-40.00", "Lidl"),
        tx("2026-11-04", "-10.00", "Unknown"),
        tx("2026-11-05", "-30.00", "Savings"),
    ]
    report = report_for(transactions, ["Shopping", "Shopping", "Groceries", "Uncategorized", "Transfers (other)"])
    november = report["months"][1]
    rows = {row["category"]: (row["group"], row["amount"]) for row in november["out_by_category"]}
    assert rows == {
        "Groceries": ("Spending", "40.00"),
        "Shopping": ("Spending", "-25.00"),
        "Uncategorized": ("Uncategorized", "10.00"),
        "Transfers (other)": ("Not spending", "30.00"),
    }
    assert sum(Decimal(amount) for _, amount in rows.values()) == Decimal(november["money_out"]) == Decimal("55.00")
    assert Decimal(report["money_out"]) == sum(Decimal(m["money_out"]) for m in report["months"])


def test_income_after_the_cutoff_day_counts_for_the_next_month():
    transactions = [
        tx("2026-10-02", "-20.00", "Lidl"),
        tx("2026-10-28", "500.00", "Family"),
        tx("2026-11-03", "-40.00", "Lidl"),
    ]
    categories = ["Groceries", "Income", "Groceries"]
    without = report_for(transactions, categories)
    october, november = report_for(transactions, categories, cutoff_day=25)["months"]
    assert [m["income"] for m in without["months"]] == ["500.00", "0"]
    assert (october["income"], november["income"]) == ("0", "500.00")
    assert october["income_moved_on"] == "500.00"
    assert november["income_arrived_early"] == "500.00"
    assert november["left_over"] == "460.00"
    assert october["money_out"] == "20.00"  # only income moves; spending stays in its month


def test_review_groups_uncategorized_by_merchant_most_frequent_first():
    transactions = [tx("2026-11-01", "-5.00", "Kiosk"), tx("2026-11-02", "-9.00", "Bar"), tx("2026-11-03", "-5.00", "kiosk ")]
    report = report_for(transactions, ["Uncategorized"] * 3)
    assert [(g["name"], g["count"]) for g in report["review"]] == [("Kiosk", 2), ("Bar", 1)]


# ---------- categorizing by hand ----------

OUT_KEY = (tx("2026-11-01", "-20.00", "Anna").date, Decimal("-20.00"), "Anna", "", 1)
IN_KEY = (tx("2026-11-02", "500.00", "Anna").date, Decimal("500.00"), "Anna", "", 1)


def test_a_rule_follows_the_direction_of_the_clicked_payments():
    assert direction_of((OUT_KEY,)) == "out"
    assert direction_of((IN_KEY,)) == "in"
    assert direction_of((OUT_KEY, IN_KEY)) is None
    assert direction_of(()) is None


def test_remembered_choice_adds_a_rule_on_top_and_keeps_the_other_direction():
    rules, _ = apply_change([Rule("anna", "Income", "in")], {}, Change("Other", (OUT_KEY,), True, "anna"))
    assert rules == [Rule("anna", "Other", "out"), Rule("anna", "Income", "in")]
    rules, _ = apply_change(rules, {}, Change("Transfers (people)", (OUT_KEY,), True, "anna"))
    assert rules == [Rule("anna", "Transfers (people)", "out"), Rule("anna", "Income", "in")]


def test_one_off_choice_is_an_override_that_wins_over_rules():
    transactions = [tx("2026-11-01", "-20.00", "Anna"), tx("2026-11-03", "-20.00", "Anna", "other day")]
    keys = transaction_keys(transactions)
    rules = [Rule("anna", "Other")]
    _, overrides = apply_change(rules, {}, Change("Eating out", (keys[0],), False, "anna"))
    categories, sources = categorize_all(transactions, keys, rules, overrides)
    assert categories == ["Eating out", "Other"]
    assert sources == ["you", "rule"]


def test_a_new_rule_removes_overrides_for_the_clicked_transactions():
    transactions = [tx("2026-11-01", "-20.00", "Anna")]
    keys = transaction_keys(transactions)
    rules, overrides = apply_change([], {keys[0]: "Eating out"}, Change("Other", (keys[0],), True, "anna"))
    assert overrides == {}
    assert categorize_all(transactions, keys, rules, overrides) == (["Other"], ["rule"])
