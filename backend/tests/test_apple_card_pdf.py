"""Apple Card PDF parser and content-based detection (synthetic text)."""
from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from parsers import detect_and_parse
from parsers.apple_card_pdf import parse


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


def _statement(charges="$90.00", new="$140.00"):
    return [
        "Statement\nApple Card Customer\n"
        "Previous Total Balance $100.00\nas of May 31, 2026\n"
        f"Total Balance {new}\n"
        "Apple Card is issued by Goldman Sachs Bank USA, Salt Lake City Branch.",
        "Payments\nDate Description Amount\n"
        "06/05/2026 ACH DEPOSIT ending in 1234 -$50.00\n"
        "Total payments for this period -$50.00\n"
        "Transactions\nDate Description Daily Cash Amount\n"
        "06/10/2026 SHOP ONE CITY ST USA 3% $2.40 $80.00\n"
        "3% Daily Cash at Shop 3% $2.40\n"
        "06/12/2026 SHOP TWO CITY ST USA (RETURN) -$10.00\n"
        "Daily Cash Adjustment -2% $0.20\n"
        "06/15/2026 SHOP THREE CITY ST USA 1% $0.20 $20.20\n"
        f"Total charges, credits and returns {charges}\n"
        "Daily Cash\nTotal Daily Cash $2.60\n"
        "Interest Charged\nTotal interest for this month $0.00\n",
    ]


def test_parses_and_reconciles():
    with patch("pdfplumber.open", return_value=_pdf(_statement(charges="$90.40", new="$140.40"))):
        rows, start, end = parse(b"x")
    assert (start, end) == (100.0, 140.4)
    by_desc = {r["raw_description"]: r for r in rows}
    assert by_desc["ACH DEPOSIT ending in 1234"]["amount"] == 50.0
    assert by_desc["SHOP TWO CITY ST USA (RETURN)"]["amount"] == 10.0
    assert by_desc["Daily Cash Adjustment"]["amount"] == -0.2
    assert rows[1]["date"] == date(2026, 6, 10)


def test_rejects_mismatched_totals():
    with patch("pdfplumber.open", return_value=_pdf(_statement(charges="$91.00", new="$141.00"))):
        with pytest.raises(ValueError, match="reconciliation"):
            parse(b"x")


def test_content_detection():
    with patch("pdfplumber.open", return_value=_pdf(_statement(charges="$90.40", new="$140.40"))):
        name, rows, start, end = detect_and_parse("anything.pdf", b"x")
    assert name == "Apple Card"
    assert len(rows) == 5
