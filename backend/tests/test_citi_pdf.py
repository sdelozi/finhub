"""Citi card PDF parsing, reconciliation and content-based detection (synthetic text)."""
from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from parsers import detect_and_parse
from parsers.citi_pdf import parse

TEXT = (
    "www.citicards.com\n"
    "JANUARY STATEMENT\n"
    "Billing Period: 12/28/25-01/27/26\n"
    "Account Summary\n"
    "Previous balance $100.00\n"
    "Payments -$50.00\n"
    "Credits -$0.00\n"
    "Purchases +$30.00\n"
    "Cash advances +$0.00\n"
    "Fees +$0.00\n"
    "Interest +$2.50\n"
    "New balance $82.50\n"
    "Account Summary\n"
    "Payments, Credits and Adjustments\n"
    "01/05 FAKE PAYMENT, THANK YOU -$50.00\n"
    "Standard Purchases\n"
    "12/29 12/30 FAKE GROCER #1 SPRINGFIELD IL $20.00\n"
    "01/10 01/11 FAKE FUEL #2 SPRINGFIELD IL $10.00\n"
    "Fees Charged\n"
    "01/12 MEMBERSHIP FEE $0.00\n"
    "Total fees charged in this billing period $0.00\n"
    "Interest Charged\n"
    "Total interest charged in this billing period $2.50\n"
)


def _pdf(text):
    pdf = MagicMock()
    page = MagicMock()
    page.extract_text.return_value = text
    pdf.pages = [page]
    pdf.__enter__ = lambda s: s
    pdf.__exit__ = MagicMock(return_value=False)
    return pdf


def _parse(text):
    with patch("pdfplumber.open", return_value=_pdf(text)):
        return parse(b"x")


def test_parses_signs_dates_interest_and_balances():
    rows, start, end = _parse(TEXT)
    assert (start, end) == (100.0, 82.5)
    assert [r["amount"] for r in rows] == [50.0, -20.0, -10.0, -2.5]
    assert rows[0]["transaction_type"] == "payment"
    assert rows[1]["date"] == date(2025, 12, 29)
    assert rows[2]["date"] == date(2026, 1, 10)
    assert rows[3]["raw_description"] == "Interest Charged"
    assert rows[3]["date"] == date(2026, 1, 27)


def test_rejects_when_rows_do_not_match_summary():
    with pytest.raises(ValueError, match="reconciliation"):
        _parse(TEXT.replace("$10.00\nFees", "$11.00\nFees"))


def test_rejects_row_outside_billing_period():
    with pytest.raises(ValueError, match="outside"):
        _parse(TEXT.replace("01/10 01/11", "02/10 02/11"))


def test_detected_by_content_not_file_name():
    with patch("pdfplumber.open", return_value=_pdf(TEXT)):
        name, rows, _, _ = detect_and_parse("1ma-statement.pdf", b"x")
    assert name == "Citi"
    assert len(rows) == 4
