"""Reading bunq exports, transaction keys and the balance check."""

from decimal import Decimal

import pytest

from logic.balance import balance_difference
from logic.bunq_reader import parse_amount, read_bunq_csv
from logic.identity import transaction_keys
from tests.conftest import DEMO, SAMPLE_EXPORT, tx


@pytest.mark.parametrize(
    "text, expected",
    [("1.000,00", "1000.00"), ("-5,00", "-5.00"), ("0,99", "0.99"), ("-1.234.567,89", "-1234567.89")],
)
def test_parse_amount_reads_german_format(text, expected):
    assert parse_amount(text) == Decimal(expected)


@pytest.mark.parametrize("text", ["1000", "1,000,00", "", "abc"])
def test_parse_amount_rejects_other_formats(text):
    with pytest.raises(ValueError):
        parse_amount(text)


def test_sample_export_is_read_completely():
    transactions = read_bunq_csv(SAMPLE_EXPORT)
    assert len(transactions) == 613
    assert str(transactions[0].date) == "2025-12-01"
    assert str(transactions[-1].date) == "2026-11-30"


def test_sample_balance_matches_the_bank_app():
    transactions = read_bunq_csv(SAMPLE_EXPORT)
    app_balance = parse_amount((DEMO / "sample_balance.txt").read_text(encoding="utf-8").strip())
    assert balance_difference(transactions, app_balance) == 0
    assert balance_difference(transactions, app_balance - Decimal("10.00")) == Decimal("10.00")


def test_identical_transactions_get_different_keys():
    coffee = tx("2026-11-03", "-3.20", "Café", "Card payment")
    keys = transaction_keys([coffee, coffee, tx("2026-11-04", "-3.20", "Café", "Card payment")])
    assert len(set(keys)) == 3
    assert [key[-1] for key in keys] == [1, 2, 1]


def test_keys_are_the_same_when_read_again():
    """The key must not depend on reading order or memory: read the file twice."""
    first = transaction_keys(read_bunq_csv(SAMPLE_EXPORT))
    second = transaction_keys(read_bunq_csv(SAMPLE_EXPORT))
    assert first == second
    assert len(set(first)) == len(first)
