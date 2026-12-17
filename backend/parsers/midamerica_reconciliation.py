"""Exact reconciliation for one explicitly identified statement account."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable


@dataclass(frozen=True)
class StatementSummary:
    opening: Decimal
    closing: Decimal
    deposit_count: int
    deposit_total: Decimal
    withdrawal_count: int
    withdrawal_total: Decimal


@dataclass(frozen=True)
class ReconciliationRow:
    transaction_type: str
    amount: Decimal


def _cents(amount: Decimal, *, allow_negative: bool = False) -> int:
    if not isinstance(amount, Decimal) or not amount.is_finite():
        raise ValueError("Invalid money value for statement reconciliation.")
    numerator, denominator = amount.as_integer_ratio()
    cents, remainder = divmod(numerator * 100, denominator)
    if remainder or (cents < 0 and not allow_negative):
        raise ValueError("Invalid money value for statement reconciliation.")
    return cents


def reconcile(summary: StatementSummary, rows: Iterable[ReconciliationRow]) -> None:
    """Raise if an account's independent summary and complete rows disagree."""
    for count in (summary.deposit_count, summary.withdrawal_count):
        if type(count) is not int or count < 0:
            raise ValueError("Invalid transaction count for statement reconciliation.")

    opening = _cents(summary.opening, allow_negative=True)
    closing = _cents(summary.closing, allow_negative=True)
    deposit_total = _cents(summary.deposit_total)
    withdrawal_total = _cents(summary.withdrawal_total)

    deposits = withdrawals = deposited = withdrawn = 0
    for row in rows:
        amount = _cents(row.amount)
        if amount == 0:
            raise ValueError("Invalid transaction amount for statement reconciliation.")
        if row.transaction_type in ("Deposit", "Dividend"):
            deposits += 1
            deposited += amount
        elif row.transaction_type == "Withdrawal":
            withdrawals += 1
            withdrawn += amount
        else:
            raise ValueError("Unsupported transaction type for statement reconciliation.")

    if (
        deposits != summary.deposit_count
        or withdrawals != summary.withdrawal_count
        or deposited != deposit_total
        or withdrawn != withdrawal_total
        or opening + deposited - withdrawn != closing
    ):
        raise ValueError("Statement reconciliation failed; counts or totals do not match.")


def reconcile_running_balances(
    opening: Decimal, rows: Iterable[tuple[ReconciliationRow, Decimal]]
) -> None:
    """Verify each printed running balance in transaction order."""
    balance = _cents(opening, allow_negative=True)
    for row, printed_balance in rows:
        amount = _cents(row.amount)
        if amount == 0:
            raise ValueError("Invalid transaction amount for statement reconciliation.")
        if row.transaction_type in ("Deposit", "Dividend"):
            balance += amount
        elif row.transaction_type == "Withdrawal":
            balance -= amount
        else:
            raise ValueError("Unsupported transaction type for statement reconciliation.")
        if balance != _cents(printed_balance, allow_negative=True):
            raise ValueError("Statement reconciliation failed; running balance does not match.")
