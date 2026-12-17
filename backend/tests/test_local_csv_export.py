"""Verify the consolidated local CSV export contract."""

import csv
import io
from datetime import date

from models import Account, Statement, Transaction


def seed_export(db):
    account = Account(name="Fictional Checking", account_type="bank_account")
    db.add(account)
    db.flush()
    first = Statement(
        account_id=account.id,
        month=3,
        year=2025,
        filename="fictional-march.pdf",
        starting_balance=100.0,
        ending_balance=90.0,
    )
    second = Statement(
        account_id=account.id,
        month=4,
        year=2025,
        filename="fictional-april.csv",
        starting_balance=90.0,
        ending_balance=80.0,
    )
    db.add_all([first, second])
    db.flush()
    db.add_all([
        Transaction(
            statement_id=first.id,
            account_id=account.id,
            date=date(2025, 3, 1),
            raw_description="REPEATED, MARKET",
            display_name="Repeated Market",
            amount=-10.0,
            category="Food",
            transaction_type="charge",
            is_excluded=False,
        ),
        Transaction(
            statement_id=first.id,
            account_id=account.id,
            date=date(2025, 3, 1),
            raw_description="REPEATED, MARKET",
            display_name="Repeated Market",
            amount=-10.0,
            category="Food",
            transaction_type="charge",
            is_excluded=False,
        ),
        Transaction(
            statement_id=second.id,
            account_id=account.id,
            date=date(2025, 4, 2),
            raw_description="INTERNAL TRANSFER",
            display_name="Internal Transfer",
            amount=-20.0,
            category="Internal Transfer",
            transaction_type="transfer",
            is_excluded=True,
        ),
    ])
    db.commit()
    return account


def read_csv(response):
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    return list(csv.DictReader(io.StringIO(response.text)))


def test_export_includes_every_row_repeats_quoting_and_exclusions(client, db):
    seed_export(db)
    response = client.get("/api/export/csv")
    assert response.status_code == 200
    rows = read_csv(response)
    assert len(rows) == 3
    assert [row["source_statement"] for row in rows] == [
        "fictional-march.pdf",
        "fictional-march.pdf",
        "fictional-april.csv",
    ]
    assert rows[0]["description"] == "REPEATED, MARKET"
    assert rows[0]["signed_amount"] == "-10.00"
    assert rows[0]["is_excluded"] == "false"
    assert rows[2]["is_excluded"] == "true"


def test_export_filters_by_month_year_and_account(client, db):
    account = seed_export(db)
    response = client.get(
        "/api/export/csv",
        params={"month": 3, "year": 2025, "account_id": account.id},
    )
    assert response.status_code == 200
    rows = read_csv(response)
    assert len(rows) == 2
    assert all(row["date"] == "2025-03-01" for row in rows)


def test_synthetic_pdf_round_trips_to_exported_csv(client, db):
    from pathlib import Path

    fixture = Path(__file__).parent / "fixtures" / "midamerica_synthetic.pdf"
    response = client.post(
        "/api/upload",
        files=[("files", ("midamerica_synthetic.pdf", fixture.read_bytes(), "application/pdf"))],
    )
    assert response.status_code == 200

    export = client.get("/api/export/csv")
    assert export.status_code == 200
    rows = read_csv(export)
    assert len(rows) == 18
    assert all(row["source_statement"] == "midamerica_synthetic.pdf" for row in rows)
    assert all(row["account"] == "1st MidAmerica CU" for row in rows)


def test_export_empty_database_has_only_header(client, db):
    response = client.get("/api/export/csv")
    assert response.status_code == 200
    rows = read_csv(response)
    assert rows == []
