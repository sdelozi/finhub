"""Exercise checking-summary extraction independently of transaction parsing."""

from decimal import Decimal
from pathlib import Path

import pdfplumber
import pytest

from parsers.midamerica_reconciliation import StatementSummary
from parsers.midamerica_summary import extract_checking_summary


SUMMARY = (
    "Primary Share Beginning Balance $5.00-\n"
    "0 Total Deposits for $0.00-\n"
    "0 Total Withdrawals for $0.00-\n"
    "Ending Balance $5.00-\n"
    "Fictional Interest Checking Beginning Balance $1,000.00-\n"
    "Other text $99.00 - 4Total Deposits for $1,500.50-\n"
    "Other information 14 Total Withdrawals for $580.00-\n"
    "Other text $8.00 Ending Balance $1,920.50-\n"
    "Date Transaction Description Amount- Balance-\n"
)


def test_extracts_labelled_checking_summary_amid_unrelated_content():
    assert extract_checking_summary(SUMMARY) == StatementSummary(
        opening=Decimal("1000.00"),
        closing=Decimal("1920.50"),
        deposit_count=4,
        deposit_total=Decimal("1500.50"),
        withdrawal_count=14,
        withdrawal_total=Decimal("580.00"),
    )


def test_extracts_summary_from_fictional_pdf():
    fixture = Path(__file__).parent / "fixtures" / "midamerica_synthetic.pdf"
    with pdfplumber.open(fixture) as pdf:
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    assert extract_checking_summary(text) == extract_checking_summary(SUMMARY)


def test_extracts_checking_when_it_is_the_first_summary():
    checking = SUMMARY[SUMMARY.index("Fictional Interest Checking"):]
    assert extract_checking_summary(checking).deposit_count == 4


@pytest.mark.parametrize(
    "old,new",
    [
        ("Checking Beginning Balance", "Savings Beginning Balance"),
        ("$1,000.00-", "$1,000.001-"),
        ("$1,000.00-", "$1,00.00-"),
        ("4Total Deposits for $1,500.50-", "4Total Deposits for $1,500.501-"),
        ("4Total Deposits for $1,500.50-", "-4Total Deposits for $1,500.50-"),
        ("$1,000.00-", "$1,000.00PRIVATE"),
        ("14 Total Withdrawals for $580.00-", "14 Total Withdrawals for UNKNOWN"),
        ("Ending Balance $1,920.50-", "Ending Balance $1,920.5-"),
        ("4Total Deposits for $1,500.50-", ""),
        ("14 Total Withdrawals for $580.00-", ""),
        ("Ending Balance $1,920.50-", ""),
        ("4Total Deposits for $1,500.50-",
         "4Total Deposits for $1,500.50-\n4 Total Deposits for $1,500.50-"),
        ("Ending Balance $1,920.50-",
         "Ending Balance $1,920.50-\nEnding Balance $1,920.50-"),
        ("Ending Balance $1,920.50-",
         "Ending Balance $1,920.50-\nEnding Balance UNKNOWN"),
    ],
)
def test_missing_malformed_or_ambiguous_fields_are_rejected(old, new):
    with pytest.raises(ValueError) as exc:
        extract_checking_summary(SUMMARY.replace(old, new))
    assert "1,500.50" not in str(exc.value)
    assert "Fictional" not in str(exc.value)


def test_multiple_checking_summaries_are_rejected():
    checking = SUMMARY[SUMMARY.index("Fictional Interest Checking"):]
    with pytest.raises(ValueError, match="ambiguous"):
        extract_checking_summary(SUMMARY + checking)


def test_fields_from_another_summary_cannot_fill_missing_checking_fields():
    text = SUMMARY.replace("14 Total Withdrawals for $580.00-\n", "")
    text = text.replace(
        "Date Transaction Description",
        "Savings Beginning Balance $7.00-\n"
        "14 Total Withdrawals for $580.00-\n"
        "Date Transaction Description",
    )
    with pytest.raises(ValueError, match="summary fields"):
        extract_checking_summary(text)


def test_fields_after_the_transaction_heading_cannot_complete_summary():
    text = SUMMARY.replace("14 Total Withdrawals for $580.00-\n", "")
    text += "14 Total Withdrawals for $580.00-\n"
    with pytest.raises(ValueError, match="summary fields"):
        extract_checking_summary(text)
