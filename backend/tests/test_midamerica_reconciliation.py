"""Reconcile fictional statement summaries without disclosing amounts."""

from decimal import Decimal, localcontext

import pytest

from parsers.midamerica_reconciliation import (
    ReconciliationRow,
    StatementSummary,
    reconcile,
    reconcile_running_balances,
)


def summary(**changes):
    values = {
        "opening": Decimal("100.00"),
        "closing": Decimal("110.30"),
        "deposit_count": 2,
        "deposit_total": Decimal("10.30"),
        "withdrawal_count": 0,
        "withdrawal_total": Decimal("0.00"),
    }
    values.update(changes)
    return StatementSummary(**values)


def rows():
    return [
        ReconciliationRow("Deposit", Decimal("10.00")),
        ReconciliationRow("Dividend", Decimal("0.30")),
    ]


def test_reconciles_exact_cents_and_dividends():
    reconcile(summary(), rows())


def test_running_balances_use_exact_cents_even_with_low_decimal_precision():
    actual = [
        (ReconciliationRow("Deposit", Decimal("10.00")), Decimal("110.00")),
        (ReconciliationRow("Dividend", Decimal("0.30")), Decimal("110.30")),
        (ReconciliationRow("Withdrawal", Decimal("11.11")), Decimal("99.19")),
    ]
    with localcontext() as context:
        context.prec = 2
        reconcile_running_balances(Decimal("100.00"), actual)


def test_running_balance_cannot_be_hidden_by_later_correct_balance():
    actual = [
        (ReconciliationRow("Deposit", Decimal("10.00")), Decimal("110.01")),
        (ReconciliationRow("Dividend", Decimal("0.30")), Decimal("110.30")),
    ]
    with pytest.raises(ValueError, match="running balance"):
        reconcile_running_balances(Decimal("100.00"), actual)


@pytest.mark.parametrize("balance", [Decimal("0.001"), Decimal("NaN"), Decimal("Infinity")])
def test_invalid_running_balance_is_rejected(balance):
    with pytest.raises(ValueError, match="reconciliation"):
        reconcile_running_balances(Decimal("100.00"), [(rows()[0], balance)])


def test_negative_opening_balance_can_reconcile():
    reconcile(summary(opening=Decimal("-1.00"), closing=Decimal("9.30")), rows())


def test_fractional_cent_precision_is_not_rounded_away():
    amount = Decimal("1.00000000000000000000000000001")
    with pytest.raises(ValueError, match="reconciliation"):
        reconcile(summary(), [ReconciliationRow("Deposit", amount)])


@pytest.mark.parametrize(
    "changes",
    [
        {"deposit_count": 3},
        {"deposit_total": Decimal("10.31")},
        {"withdrawal_count": 1},
        {"withdrawal_total": Decimal("0.01")},
        {"opening": Decimal("100.01")},
        {"closing": Decimal("110.31")},
    ],
)
def test_each_discrepancy_fails_without_exposing_values(changes):
    with pytest.raises(ValueError, match="reconciliation") as exc:
        reconcile(summary(**changes), rows())
    assert "110." not in str(exc.value)
    assert "100." not in str(exc.value)


def test_offsetting_deposits_and_withdrawals_do_not_mask_missing_rows():
    actual = [
        ReconciliationRow("Deposit", Decimal("10.00")),
        ReconciliationRow("Withdrawal", Decimal("10.00")),
    ]
    with pytest.raises(ValueError, match="reconciliation"):
        reconcile(summary(opening=Decimal("100.00"), closing=Decimal("100.00")), actual)


def test_repeated_rows_are_counted_separately():
    actual = [ReconciliationRow("Withdrawal", Decimal("5.00"))] * 2
    reconcile(
        summary(
            closing=Decimal("90.00"),
            deposit_count=0,
            deposit_total=Decimal("0.00"),
            withdrawal_count=2,
            withdrawal_total=Decimal("10.00"),
        ),
        actual,
    )


@pytest.mark.parametrize("amount", [Decimal("0.001"), Decimal("-1"), Decimal("NaN"), Decimal("Infinity")])
def test_invalid_summary_money_is_rejected(amount):
    with pytest.raises(ValueError, match="reconciliation"):
        reconcile(summary(deposit_total=amount), rows())


@pytest.mark.parametrize("amount", [Decimal("0"), Decimal("-1"), Decimal("1.001"), Decimal("NaN")])
def test_invalid_transaction_amount_is_rejected(amount):
    with pytest.raises(ValueError, match="reconciliation"):
        reconcile(summary(), [ReconciliationRow("Deposit", amount)])


def test_unknown_transaction_type_is_rejected():
    with pytest.raises(ValueError, match="reconciliation"):
        reconcile(summary(), [ReconciliationRow("Transfer", Decimal("10.00"))])


@pytest.mark.parametrize("count", [-1, True, 1.5])
def test_invalid_count_is_rejected(count):
    with pytest.raises(ValueError, match="reconciliation"):
        reconcile(summary(deposit_count=count), rows())
