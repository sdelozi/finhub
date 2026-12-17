"""Discover PDF/CSV parsing and content-based detection (synthetic text)."""
from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from parsers import detect_and_parse
from parsers.discover_pdf import parse

PDF_TEXT = (
    "JANE SAMPLE Acct ending 1234\n"
    "Activity Period: Dec 21, 2025 - Jan 20, 2026\n"
    "Transactions\n"
    "Trans. Post Date Description Amount Category\n"
    "12/22/25 12/22/25 FAKE DINER #1 SPRINGFIELD IL $ 25.50 Restaurants\n"
    "01/05/26 01/06/26 INTERNET PAYMENT - THANK YOU $ -100.00 Payments and Credits\n"
    "01/10/26 01/11/26 SQ *FAKE SHOP MO $ 9.99\n"
    "ABC123456789\n"
)


def _pdf(text):
    pdf = MagicMock()
    page = MagicMock()
    page.extract_text.return_value = text
    pdf.pages = [page]
    pdf.__enter__ = lambda s: s
    pdf.__exit__ = MagicMock(return_value=False)
    return pdf


def test_parses_rows_signs_and_continuation():
    with patch("pdfplumber.open", return_value=_pdf(PDF_TEXT)):
        rows, start, end = parse(b"x")
    assert (start, end) == (None, None)
    assert [r["amount"] for r in rows] == [-25.5, 100.0, -9.99]
    assert rows[0]["date"] == date(2025, 12, 22)
    assert rows[0]["original_institution_category"] == "Restaurants"
    assert rows[2]["raw_description"] == "SQ *FAKE SHOP MOABC123456789"
    assert rows[2]["original_institution_category"] is None


def test_rejects_unparseable_line_and_out_of_period():
    bad = PDF_TEXT.replace("$ 25.50", "25.50")
    with patch("pdfplumber.open", return_value=_pdf(bad)):
        with pytest.raises(ValueError, match="could not parse"):
            parse(b"x")
    late = PDF_TEXT.replace("01/10/26 01/11/26", "03/10/26 03/11/26")
    with patch("pdfplumber.open", return_value=_pdf(late)):
        with pytest.raises(ValueError, match="outside the activity period"):
            parse(b"x")


def test_pdf_detected_by_content_not_name():
    with patch("pdfplumber.open", return_value=_pdf(PDF_TEXT)):
        name, rows, _, _ = detect_and_parse("1stmidamerica.pdf", b"x")
    assert name == "Discover"
    assert len(rows) == 3


def test_csv_detected_by_headers_not_name():
    csv = (
        "Trans. Date,Post Date,Description,Amount,Category\n"
        '01/05/2026,01/06/2026,"FAKE SHOP",12.34,"Shopping"\n'
    )
    name, rows, _, _ = detect_and_parse("citi_export.csv", csv.encode())
    assert name == "Discover"
    assert rows[0]["amount"] == -12.34
