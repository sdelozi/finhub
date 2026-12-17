"""Exercise real PDF extraction with independently specified fictional rows."""

import csv
import io
import re
from decimal import Decimal
from pathlib import Path

import pdfplumber

from models import Statement, Transaction
from parsers import detect_and_parse
from tests.synthetic_midamerica_pdf import make_statement_pdf


FIXTURES = Path(__file__).parent / "fixtures"


def expected_rows():
    path = FIXTURES / "midamerica_synthetic_expected.csv"
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def test_pdf_fixture_matches_fictional_generator():
    assert (FIXTURES / "midamerica_synthetic.pdf").read_bytes() == make_statement_pdf()


def test_fixture_retains_multipage_graphics_and_transcription_structure():
    with pdfplumber.open(FIXTURES / "midamerica_synthetic.pdf") as pdf:
        assert len(pdf.pages) == 3
        assert [len(page.images) for page in pdf.pages] == [3, 2, 4]
        assert [len(page.rects) for page in pdf.pages] == [39, 6, 19]
        assert [len(page.lines) for page in pdf.pages] == [71, 2, 93]
        assert len(pdf.pages[2].curves) == 31
        page_lines = [(page.extract_text() or "").splitlines() for page in pdf.pages]
        dated = [
            line for lines in page_lines for line in lines
            if re.match(r"^\d{2}/\d{2} ", line)
        ]
        assert [sum(bool(re.match(r"^\d{2}/\d{2} ", line)) for line in lines)
                for lines in page_lines] == [15, 3, 0]
        assert len(page_lines[2]) >= 75
        words = pdf.pages[0].extract_words()
        first_date = next(word for word in words if word["text"] == "03/01")
        first_amount = next(word for word in words if word["text"] == "$1,000.00-"
                            and abs(word["top"] - first_date["top"]) < 2)
        assert 35 <= first_date["x0"] <= 37
        assert 464 <= first_amount["x0"] <= 466
        assert 560 <= first_date["top"] <= 570

    with (FIXTURES / "midamerica_synthetic_transcription.csv").open(
        encoding="utf-8", newline=""
    ) as file:
        transcription = list(csv.reader(file))
    assert len(transcription) == 46
    assert sum(not row for row in transcription) == 5
    assert all(len(row) <= 1 for row in transcription)
    transcribed_transactions = [
        row[0] for row in transcription
        if row and re.match(r"^\d{2}/\d{2} ", row[0])
    ]
    assert transcribed_transactions == dated

    amounts = [Decimal(row["amount"]) for row in expected_rows()]
    assert len(amounts) == 18
    assert sum(amount for amount in amounts if amount > 0) == Decimal("1500.50")
    assert sum(amount for amount in amounts if amount < 0) == Decimal("-580.00")
    assert Decimal("1000.00") + sum(amounts) == Decimal("1920.50")


def test_real_pdf_extracts_all_expected_transactions():
    account, rows, beginning, ending = detect_and_parse(
        "midamerica_synthetic.pdf", (FIXTURES / "midamerica_synthetic.pdf").read_bytes()
    )

    assert account == "1st MidAmerica CU"
    assert (beginning, ending) == (1000.0, 1920.5)
    assert [
        {
            "date": row["date"].isoformat(),
            "description": row["raw_description"],
            "amount": f'{row["amount"]:.2f}',
            "transaction_type": row["transaction_type"],
        }
        for row in rows
    ] == expected_rows()


def test_real_pdf_upload_keeps_every_expected_transaction(client):
    response = client.post(
        "/api/upload",
        files=[
            (
                "files",
                (
                    "midamerica_synthetic.pdf",
                    io.BytesIO((FIXTURES / "midamerica_synthetic.pdf").read_bytes()),
                    "application/pdf",
                ),
            )
        ],
    )
    assert response.status_code == 200
    assert response.json()[0]["imported"] == len(expected_rows())

    response = client.get("/api/transactions?show_excluded=true&page_size=200")
    assert response.status_code == 200
    rows = response.json()["items"]
    assert [
        {
            "date": row["date"],
            "description": row["raw_description"],
            "amount": f'{row["amount"]:.2f}',
            "transaction_type": row["transaction_type"],
        }
        for row in rows
    ] == expected_rows()


def test_previous_upload_does_not_leak_to_next_test(db):
    assert db.query(Statement).count() == 0
    assert db.query(Transaction).count() == 0
