"""Verify that transaction-looking PDF rows cannot disappear silently."""

from unittest.mock import MagicMock, patch

import pytest

from models import Account, Statement, Transaction
from parsers.first_midamerica import parse


HEADER = (
    "Statement For: 03/01/2025 - 03/31/2025\n"
    "Interest Checking Beginning Balance $100.00-\n"
    "1 Total Deposits for $10.00-\n"
    "0 Total Withdrawals for $0.00-\n"
    "Ending Balance $110.00-\n"
    "Interest Checking Transaction Detail\n"
    "Date Transaction Description Amount- Balance-\n"
)
EMPTY_HEADER = HEADER.replace(
    "1 Total Deposits for $10.00-", "0 Total Deposits for $0.00-"
).replace("Ending Balance $110.00-", "Ending Balance $100.00-")


def pdf_mock(*page_texts):
    pdf = MagicMock()
    pdf.pages = []
    for text in page_texts:
        page = MagicMock()
        page.extract_text.return_value = text
        pdf.pages.append(page)
    pdf.__enter__ = lambda self: self
    pdf.__exit__ = MagicMock(return_value=False)
    return pdf


@pytest.mark.parametrize(
    "unparsed",
    [
        "03/02 Transfer SAMPLE 2.00- 108.00-",
        "03/02 Withdrawal SAMPLE not-an-amount 108.00-",
        "3/02 Withdrawal SAMPLE 2.00- 108.00-",
        "03/02/2025 Withdrawal SAMPLE 2.00- 108.00-",
        "03/02 Withdrawal MULTILINE DESCRIPTION",
    ],
)
def test_unrecognized_dated_line_raises_without_exposing_contents(unparsed):
    first_page = HEADER + "03/01 Deposit SAMPLE 10.00- 110.00-\n"
    with patch("pdfplumber.open", return_value=pdf_mock(first_page, unparsed)):
        with pytest.raises(ValueError, match="page 2") as exc:
            parse(b"fake", is_pdf=True)
    assert "SAMPLE" not in str(exc.value)


def test_image_only_page_before_content_is_rejected():
    first_page = HEADER + "03/01 Deposit SAMPLE 10.00- 110.00-\n"
    with patch("pdfplumber.open", return_value=pdf_mock(first_page, None, "Information")):
        with pytest.raises(ValueError, match="page 2"):
            parse(b"fake", is_pdf=True)


def test_trailing_image_only_page_is_allowed_when_reconciled():
    first_page = HEADER + "03/01 Deposit SAMPLE 10.00- 110.00-\n"
    with patch("pdfplumber.open", return_value=pdf_mock(first_page, None)):
        rows, _, _ = parse(b"fake", is_pdf=True)
    assert len(rows) == 1


def test_trailing_image_only_page_cannot_hide_missing_transactions():
    with patch("pdfplumber.open", return_value=pdf_mock(HEADER, None)):
        with pytest.raises(ValueError, match="reconciliation"):
            parse(b"fake", is_pdf=True)


def test_all_image_only_pdf_is_rejected():
    with patch("pdfplumber.open", return_value=pdf_mock(None, None)):
        with pytest.raises(ValueError, match="image-only"):
            parse(b"fake", is_pdf=True)


def test_standalone_date_on_information_page_is_not_treated_as_transaction():
    first_page = HEADER + "03/01 Deposit SAMPLE 10.00- 110.00-\n"
    with patch("pdfplumber.open", return_value=pdf_mock(first_page, "Information\n03/31")):
        rows, _, _ = parse(b"fake", is_pdf=True)
    assert len(rows) == 1


def test_missing_transaction_heading_is_rejected():
    page = (
        "Statement For: 03/01/2025 - 03/31/2025\n"
        "Date Activity Description Amount Balance\n"
        "03/01 Deposit SAMPLE 10.00- 110.00-\n"
    )
    with patch("pdfplumber.open", return_value=pdf_mock(page)):
        with pytest.raises(ValueError, match="transaction.*heading") as exc:
            parse(b"fake", is_pdf=True)
    assert "SAMPLE" not in str(exc.value)


def test_recognized_heading_without_rows_returns_empty():
    with patch("pdfplumber.open", return_value=pdf_mock(EMPTY_HEADER)):
        rows, _, _ = parse(b"fake", is_pdf=True)
    assert rows == []


def test_upload_missing_heading_does_not_persist_records(client, db):
    page = "Statement For: 03/01/2025 - 03/31/2025\nDate Activity\n"
    with patch("pdfplumber.open", return_value=pdf_mock(page)):
        response = client.post(
            "/api/upload",
            files=[("files", ("test.pdf", b"fake", "application/pdf"))],
        )
    assert response.status_code == 400
    assert "transaction" in response.json()["detail"].lower()
    assert "heading" in response.json()["detail"].lower()
    assert db.query(Account).count() == 0
    assert db.query(Statement).count() == 0
    assert db.query(Transaction).count() == 0


def test_upload_empty_recognized_table_reports_no_transactions(client):
    with patch("pdfplumber.open", return_value=pdf_mock(EMPTY_HEADER)):
        response = client.post(
            "/api/upload",
            files=[("files", ("test.pdf", b"fake", "application/pdf"))],
        )
    assert response.status_code == 400
    assert "No transactions found" in response.json()["detail"]


def test_upload_rejects_unparsed_rows_without_persisting_partial_results(client, db):
    page = (
        HEADER
        + "03/01 Deposit SAMPLE 10.00- 110.00-\n"
        + "03/02 Transfer SAMPLE 2.00- 108.00-\n"
    )
    with patch("pdfplumber.open", return_value=pdf_mock(page)):
        response = client.post(
            "/api/upload",
            files=[("files", ("test.pdf", b"fake", "application/pdf"))],
        )
    assert response.status_code == 400
    assert "page 1" in response.json()["detail"]
    assert "SAMPLE" not in response.json()["detail"]
    assert db.query(Account).count() == 0
    assert db.query(Statement).count() == 0
    assert db.query(Transaction).count() == 0
