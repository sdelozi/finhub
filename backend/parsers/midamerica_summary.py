"""Extract the checking summary from the supported MidAmerica PDF text layout."""

import re
from decimal import Decimal

from parsers.midamerica_reconciliation import StatementSummary


_MONEY = r"\$?(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}-?(?![\w.,-])"
_COUNT = r"(?<![\d,.-])(?:\d{1,3}(?:,\d{3})+|\d+)"
_BEGINNING_LABEL = re.compile(r"\bBeginning Balance\b", re.IGNORECASE)
_CHECKING_LABEL = re.compile(r"\bChecking(?:[A-Z]{1,3}\d+\s*|\s+)$", re.IGNORECASE)
_TABLE_HEADING = "Date Transaction Description Amount- Balance-"
_BEGINNING_VALUE = re.compile(rf"^\s+({_MONEY})")
_ENDING_VALUE = re.compile(rf"\bEnding Balance\s+({_MONEY})", re.IGNORECASE)
_DEPOSITS = re.compile(
    rf"({_COUNT})\s*Total Deposits\s+for\s+({_MONEY})", re.IGNORECASE
)
_WITHDRAWALS = re.compile(
    rf"({_COUNT})\s*Total Withdrawals\s+for\s+({_MONEY})", re.IGNORECASE
)


def _money(value: str) -> Decimal:
    return Decimal(value.replace("$", "").replace(",", "").removesuffix("-"))


def _one(pattern: re.Pattern[str], text: str) -> re.Match[str]:
    matches = list(pattern.finditer(text))
    if len(matches) != 1:
        raise ValueError("Missing, malformed, or ambiguous checking summary fields in PDF.")
    return matches[0]


def extract_checking_summary(text: str) -> StatementSummary:
    """Extract one labelled checking summary; this does not select its table."""
    beginnings = list(_BEGINNING_LABEL.finditer(text))
    checking = [
        match
        for match in beginnings
        if _CHECKING_LABEL.search(text[text.rfind("\n", 0, match.start()) + 1:match.start()])
    ]
    if len(checking) != 1:
        raise ValueError("Missing or ambiguous checking account summary in PDF.")

    beginning = checking[0]
    limits = [
        match.start() for match in beginnings if match.start() > beginning.start()
    ]
    heading = text.find(_TABLE_HEADING, beginning.end())
    if heading != -1:
        limits.append(heading)
    section = text[beginning.end():min(limits, default=len(text))]

    opening = _BEGINNING_VALUE.match(section)
    if opening is None:
        raise ValueError("Missing, malformed, or ambiguous checking summary fields in PDF.")
    for label in ("Ending Balance", "Total Deposits", "Total Withdrawals"):
        if len(re.findall(rf"(?<![A-Za-z]){label}(?![A-Za-z])", section, re.IGNORECASE)) != 1:
            raise ValueError("Missing, malformed, or ambiguous checking summary fields in PDF.")
    closing = _one(_ENDING_VALUE, section)
    deposits = _one(_DEPOSITS, section)
    withdrawals = _one(_WITHDRAWALS, section)
    if not opening.end() <= deposits.start() < withdrawals.start() < closing.start():
        raise ValueError("Missing, malformed, or ambiguous checking summary fields in PDF.")
    return StatementSummary(
        opening=_money(opening.group(1)),
        closing=_money(closing.group(1)),
        deposit_count=int(deposits.group(1).replace(",", "")),
        deposit_total=_money(deposits.group(2)),
        withdrawal_count=int(withdrawals.group(1).replace(",", "")),
        withdrawal_total=_money(withdrawals.group(2)),
    )
