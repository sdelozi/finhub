"""Verify reconciliation is enforced during parsing and before upload."""

from unittest.mock import patch

import pytest

from models import Account, Statement, Transaction
from parsers.first_midamerica import parse
from tests.synthetic_midamerica_pdf import PAGE_TEXT
from tests.test_midamerica_pdf_unparsed import pdf_mock


def pages():
    return ["\n".join(lines) for lines in PAGE_TEXT]


@pytest.mark.parametrize(
    "old,new",
    [
        ("4 Total Deposits for $1,500.50-", "5 Total Deposits for $1,500.50-"),
        ("14 Total Withdrawals for $580.00-", "15 Total Withdrawals for $580.00-"),
        ("4 Total Deposits for $1,500.50-", "4 Total Deposits for $1,500.51-"),
        ("14 Total Withdrawals for $580.00-", "14 Total Withdrawals for $580.01-"),
        ("Ending Balance $1,920.50-", "Ending Balance $1,920.51-"),
        ("Interest Checking Beginning Balance $1,000.00-",
         "Interest Checking Beginning Balance $1,000.01-"),
        ("4 Total Deposits for $1,500.50-", ""),
        ("$1,000.00- $2,000.00-", "$1,000.001- $2,000.00-"),
        ("$1,000.00- $2,000.00-", "$1,00.00- $2,000.00-"),
        ("$1,000.00- $2,000.00-", "$0.00- $2,000.00-"),
    ],
)
def test_inconsistent_statement_fails_without_exposing_values(old, new):
    text = pages()
    text[0] = text[0].replace(old, new)
    with patch("pdfplumber.open", return_value=pdf_mock(*text)):
        with pytest.raises(ValueError) as exc:
            parse(b"fake", is_pdf=True)
    assert "PAYROLL" not in str(exc.value)
    assert "1,500.50" not in str(exc.value)


def test_reconciliation_failure_does_not_persist_records(client, db):
    text = pages()
    text[0] = text[0].replace("14 Total Withdrawals", "15 Total Withdrawals")
    with patch("pdfplumber.open", return_value=pdf_mock(*text)):
        response = client.post(
            "/api/upload",
            files=[("files", ("test.pdf", b"fake", "application/pdf"))],
        )
    assert response.status_code == 400
    assert "reconciliation" in response.json()["detail"]
    assert "PAYROLL" not in response.json()["detail"]
    assert db.query(Account).count() == 0
    assert db.query(Statement).count() == 0
    assert db.query(Transaction).count() == 0


def test_dividend_is_counted_as_a_deposit():
    with patch("pdfplumber.open", return_value=pdf_mock(*pages())):
        rows, opening, closing = parse(b"fake", is_pdf=True)
    assert len(rows) == 18
    assert (opening, closing) == (1000.0, 1920.5)


@pytest.mark.parametrize(
    "page,old,new",
    [
        (0, "$1,960.00-", "$1,960.01-"),
        (1, "$1,620.00-", "$1,620.01-"),
    ],
)
def test_wrong_running_balance_fails_even_when_summary_totals_match(page, old, new):
    text = pages()
    assert old in text[page]
    text[page] = text[page].replace(old, new, 1)
    with patch("pdfplumber.open", return_value=pdf_mock(*text)):
        with pytest.raises(ValueError, match="running balance") as exc:
            parse(b"fake", is_pdf=True)
    assert new not in str(exc.value)


def test_wrong_running_balance_upload_is_rejected_without_persistence(client, db):
    text = pages()
    text[1] = text[1].replace("$1,620.00-", "$1,620.01-", 1)
    with patch("pdfplumber.open", return_value=pdf_mock(*text)):
        response = client.post(
            "/api/upload",
            files=[("files", ("test.pdf", b"fake", "application/pdf"))],
        )
    assert response.status_code == 400
    assert "running balance" in response.json()["detail"]
    assert "$1,620.01" not in response.json()["detail"]
    assert db.query(Account).count() == 0
    assert db.query(Statement).count() == 0
    assert db.query(Transaction).count() == 0


def test_offsetting_amount_errors_do_not_pass_summary_reconciliation():
    text = pages()
    text[0] = text[0].replace(
        "03/02 Withdrawal CARD GROCERY SAMPLE $40.00-",
        "03/02 Withdrawal CARD GROCERY SAMPLE $41.00-",
    ).replace(
        "03/03 Withdrawal ACH UTILITY SAMPLE $20.00-",
        "03/03 Withdrawal ACH UTILITY SAMPLE $19.00-",
    )
    with patch("pdfplumber.open", return_value=pdf_mock(*text)):
        with pytest.raises(ValueError, match="running balance"):
            parse(b"fake", is_pdf=True)


def test_dated_rows_on_page_without_continuation_heading_are_rejected():
    text = pages()
    text[1] = text[1].replace("Date Transaction Description Amount- Balance-", "")
    with patch("pdfplumber.open", return_value=pdf_mock(*text)):
        with pytest.raises(ValueError, match="page 2"):
            parse(b"fake", is_pdf=True)


def test_wrong_checking_account_continuation_is_rejected_without_persisting(client, db):
    text = pages()
    text[1] = text[1].replace(
        "Interest Checking Transaction Detail Continued",
        "Other Interest Checking Transaction Detail Continued",
    )
    with patch("pdfplumber.open", return_value=pdf_mock(*text)):
        response = client.post(
            "/api/upload",
            files=[("files", ("test.pdf", b"fake", "application/pdf"))],
        )
    assert response.status_code == 400
    assert "continuation" in response.json()["detail"]
    assert db.query(Account).count() == 0
    assert db.query(Statement).count() == 0
    assert db.query(Transaction).count() == 0


def test_unlabelled_single_page_table_is_rejected_without_persisting(client, db):
    text = pages()[0].replace("Interest Checking Transaction Detail\n", "")
    with patch("pdfplumber.open", return_value=pdf_mock(text)):
        response = client.post(
            "/api/upload",
            files=[("files", ("test.pdf", b"fake", "application/pdf"))],
        )
    assert response.status_code == 400
    assert "associate" in response.json()["detail"]
    assert db.query(Account).count() == 0
    assert db.query(Statement).count() == 0
    assert db.query(Transaction).count() == 0
