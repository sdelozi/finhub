"""Verify PDF transaction dates against their statement period."""

from datetime import date
from unittest.mock import patch

import pytest

from models import Account, Statement, Transaction
from parsers.first_midamerica import parse
from tests.test_midamerica_pdf_unparsed import pdf_mock


def statement(period, *rows):
    return (
        f"Statement For: {period}\n"
        "Interest Checking Beginning Balance $100.00-\n"
        f"{len(rows)} Total Deposits for ${len(rows) * 10}.00-\n"
        "0 Total Withdrawals for $0.00-\n"
        f"Ending Balance ${100 + len(rows) * 10}.00-\n"
        "Interest Checking Transaction Detail\n"
        "Date Transaction Description Amount- Balance-\n"
        + "".join(
            f"{row} Deposit PRIVATE-EXAMPLE 10.00- {100 + index * 10}.00-\n"
            for index, row in enumerate(rows, start=1)
        )
    )


@pytest.mark.parametrize(
    "period,dates,expected",
    [
        ("12/20/2024 - 01/10/2025", ["12/20", "12/31", "01/01", "01/10"],
         [date(2024, 12, 20), date(2024, 12, 31), date(2025, 1, 1), date(2025, 1, 10)]),
        ("02/01/2024 - 02/29/2024", ["02/01", "02/29"],
         [date(2024, 2, 1), date(2024, 2, 29)]),
        ("12/01/2023 - 03/01/2024", ["02/29"], [date(2024, 2, 29)]),
    ],
)
def test_dates_within_period(period, dates, expected):
    with patch("pdfplumber.open", return_value=pdf_mock(statement(period, *dates))):
        rows, _, _ = parse(b"fake", is_pdf=True)
    assert [row["date"] for row in rows] == expected


@pytest.mark.parametrize(
    "period,txn_date",
    [
        ("03/01/2025 - 03/31/2025", "04/01"),
        ("03/01/2025 - 03/31/2025", "02/28"),
        ("02/01/2025 - 03/01/2025", "02/29"),
        ("03/01/2025 - 03/31/2025", "13/32"),
        ("01/01/2024 - 12/31/2025", "06/15"),
    ],
)
def test_invalid_out_of_range_or_ambiguous_transaction_fails(period, txn_date):
    with patch("pdfplumber.open", return_value=pdf_mock(statement(period, txn_date))):
        with pytest.raises(ValueError, match="transaction date.*page 1") as exc:
            parse(b"fake", is_pdf=True)
    assert "PRIVATE-EXAMPLE" not in str(exc.value)
    assert txn_date not in str(exc.value)


@pytest.mark.parametrize(
    "period",
    [
        "02/30/2025 - 03/31/2025",
        "03/01/2025 - 02/28/2025",
        "03/01/2025 - 13/31/2025",
    ],
)
def test_invalid_statement_period_fails_without_disclosing_period(period):
    with patch("pdfplumber.open", return_value=pdf_mock(statement(period, "03/10"))):
        with pytest.raises(ValueError, match="statement period") as exc:
            parse(b"fake", is_pdf=True)
    assert period not in str(exc.value)


def test_invalid_date_upload_is_rejected_without_persisting_records(client, db):
    page = statement("12/20/2024 - 01/10/2025", "12/31", "02/01")
    with patch("pdfplumber.open", return_value=pdf_mock(page)):
        response = client.post(
            "/api/upload",
            files=[("files", ("test.pdf", b"fake", "application/pdf"))],
        )
    assert response.status_code == 400
    assert "transaction date" in response.json()["detail"]
    assert "PRIVATE-EXAMPLE" not in response.json()["detail"]
    assert db.query(Account).count() == 0
    assert db.query(Statement).count() == 0
    assert db.query(Transaction).count() == 0


def test_cross_year_upload_stores_both_years(client, db):
    page = statement("12/20/2024 - 01/10/2025", "12/31", "01/01")
    with patch("pdfplumber.open", return_value=pdf_mock(page)):
        response = client.post(
            "/api/upload",
            files=[("files", ("test.pdf", b"fake", "application/pdf"))],
        )
    assert response.status_code == 200
    assert response.json()[0]["imported"] == 2
    dates = [txn.date for txn in db.query(Transaction).order_by(Transaction.date)]
    assert dates == [date(2024, 12, 31), date(2025, 1, 1)]
