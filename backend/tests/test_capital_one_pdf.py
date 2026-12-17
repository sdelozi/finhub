"""Capital One Savor PDF parser and content-based PDF detection (synthetic text)."""
from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from parsers import detect_and_parse
from parsers.capital_one_pdf import parse


def _pdf(page_texts):
    pdf = MagicMock()
    pages = []
    for t in page_texts:
        p = MagicMock()
        p.extract_text.return_value = t
        pages.append(p)
    pdf.pages = pages
    pdf.__enter__ = lambda s: s
    pdf.__exit__ = MagicMock(return_value=False)
    return pdf


def _statement(credits_total="$150.00", fees="$0.00", new="$275.50"):
    return [
        "Savor Credit Card | World Elite Mastercard ending in 1234\n"
        "Dec 21, 2025 - Jan 20, 2026 | 31 days in Billing Cycle\n"
        "Payment Information Account Summary\n"
        "Payment Due Date For online and phone payments, the Previous Balance $300.00\n"
        "Feb 14, 2026\n"
        "on the statement closing date when Payments - $100.00\n"
        "Other Credits - $50.00\n"
        "Transactions + $125.50\n"
        "Cash Advances + $0.00\n"
        f"$275.50 $25.00 Fees Charged + {fees}\n"
        "Interest Charged + $0.00\n"
        f"by your due date New Balance = {new}\n",
        "TEST USER #1234: Payments, Credits and Adjustments\n"
        "Trans Date Post Date Description Amount\n"
        "Jan 5 Jan 6 CAPITAL ONE MOBILE PYMT - $100.00\n"
        "Dec 30 Jan 2 MERCHANT REFUND - $50.00\n"
        "TEST USER #1234: Transactions\n"
        "Dec 28 Dec 31 COFFEE SHOP $25.50\n"
        "Jan 10 Jan 12 GROCERY STORE $100.00\n"
        "TEST USER #1234: Total Transactions $125.50\n"
        "Total Transactions for This Period $125.50\n"
        "Fees\n"
        "Total Fees for This Period $0.00\n"
        "Interest Charged\n"
        "Total Interest for This Period $0.00\n"
        "Totals Year-to-Date\n",
        "",
    ]


def test_parses_rows_dates_and_balances():
    with patch("pdfplumber.open", return_value=_pdf(_statement())):
        rows, start, end = parse(b"x")
    assert (start, end) == (300.0, 275.5)
    assert [(r["date"], r["amount"], r["transaction_type"]) for r in rows] == [
        (date(2026, 1, 5), 100.0, "payment"),
        (date(2025, 12, 30), 50.0, "payment"),
        (date(2025, 12, 28), -25.5, "charge"),
        (date(2026, 1, 10), -100.0, "charge"),
    ]


def test_reconciliation_mismatch_is_rejected():
    pages = _statement()
    pages[1] = pages[1].replace("GROCERY STORE $100.00", "GROCERY STORE $101.00")
    with patch("pdfplumber.open", return_value=_pdf(pages)):
        with pytest.raises(ValueError, match="reconciliation"):
            parse(b"x")


def test_detected_from_content_not_filename():
    with patch("pdfplumber.open", return_value=_pdf(_statement())):
        account, rows, _, _ = detect_and_parse("whatever.pdf", b"x")
    assert account == "Capital One Savor"
    assert len(rows) == 4


def test_unknown_pdf_is_rejected():
    with patch("pdfplumber.open", return_value=_pdf(["Some other bank statement"])):
        with pytest.raises(ValueError, match="Unrecognized"):
            detect_and_parse("1stmid.pdf", b"x")
