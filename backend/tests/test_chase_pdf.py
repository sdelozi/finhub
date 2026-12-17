"""Chase card PDF parsing, reconciliation and content-based detection (synthetic text)."""
from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from parsers import detect_and_parse
from parsers.chase_pdf import parse

TEXT = (
    "www.chase.com/amazon\n"
    "Opening/Closing Date 12/28/25 - 01/27/26\n"
    "Previous Balance $100.00\n"
    "Payment, Credits -$50.00\n"
    "Purchases +$20.86\n"
    "Cash Advances $0.00\n"
    "B`alance Transfers $0.00\n"
    "Fees Charged $0.00\n"
    "Interest Charged $0.00\n"
    "New Balance $70.86\n"
    "AACCCCOOUUNNTT AACCTTIIVVIITTYY\n"
    "PAYMENTS AND OTHER CREDITS\n"
    "01/05 Payment Thank You-Web -50.00\n"
    "PURCHASE\n"
    "12/29 FAKE STORE 800-555-0100 WA 20.00\n"
    "Order Number 111-1111111-1111111\n"
    "01/10 FAKE DIGITAL .86\n"
    "2026 Totals Year-to-Date\n"
    "Total fees charged in 2026 $0.00\n"
    "INTEREST CHARGES\n"
    "PURCHASES AND REDEMPTIONS\n"
    "01/08 FAKE DIGITAL SVCS 4.99 499\n"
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


def test_parses_signs_dates_small_amounts_and_ignores_rewards():
    rows, start, end = _parse(TEXT)
    assert (start, end) == (100.0, 70.86)
    assert [r["amount"] for r in rows] == [50.0, -20.0, -0.86]
    assert rows[0]["transaction_type"] == "payment"
    assert rows[1]["date"] == date(2025, 12, 29)
    assert rows[2]["date"] == date(2026, 1, 10)


def test_no_payments_section():
    text = TEXT.replace("PAYMENTS AND OTHER CREDITS\n01/05 Payment Thank You-Web -50.00\n", "")
    text = text.replace("Payment, Credits -$50.00", "Payment, Credits $0.00").replace("$70.86", "$120.86")
    rows, _, end = _parse(text)
    assert end == 120.86 and len(rows) == 2


def test_interest_becomes_synthetic_row():
    text = TEXT.replace("Interest Charged $0.00", "Interest Charged $1.00").replace("$70.86", "$71.86")
    rows, _, _ = _parse(text)
    assert rows[-1]["raw_description"] == "Interest Charged"
    assert rows[-1]["amount"] == -1.0


def test_reconciliation_failure():
    with pytest.raises(ValueError, match="reconciliation"):
        _parse(TEXT.replace("FAKE STORE 800-555-0100 WA 20.00", "FAKE STORE 800-555-0100 WA 21.00"))


def test_row_outside_period_rejected():
    with pytest.raises(ValueError, match="outside"):
        _parse(TEXT.replace("01/10 FAKE DIGITAL", "03/10 FAKE DIGITAL"))


def test_cash_advance_rejected():
    with pytest.raises(ValueError, match="cash advances"):
        _parse(TEXT.replace("Cash Advances $0.00", "Cash Advances $5.00"))


def test_detected_by_content_with_neutral_name():
    with patch("pdfplumber.open", return_value=_pdf(TEXT)):
        name, rows, _, _ = detect_and_parse("statement.pdf", b"x")
    assert name == "Chase Prime Visa" and len(rows) == 3