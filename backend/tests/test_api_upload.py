"""Tests for POST /api/upload endpoint."""
import io
import pytest
from models import Account, Statement, Transaction


def _make_chase_csv(rows_data=None):
    if rows_data is None:
        rows_data = [
            ("03/15/2025", "STARBUCKS STORE 123", "Food & Drink", "Sale", "-5.75"),
            ("03/16/2025", "KROGER #0042", "Supermarkets", "Sale", "-85.23"),
            ("03/20/2025", "PAYMENT THANK YOU", "", "Payment", "500.00"),
        ]
    lines = ["Transaction Date,Post Date,Description,Category,Type,Amount"]
    for date, desc, cat, typ, amt in rows_data:
        lines.append(f"{date},{date},{desc},{cat},{typ},{amt}")
    return "\n".join(lines)


def _make_discover_csv():
    return (
        "Trans. Date,Post Date,Description,Amount,Category\n"
        "03/15/2025,03/16/2025,KROGER #0042,29.99,Supermarkets\n"
        "03/17/2025,03/18/2025,SHELL OIL,40.00,Gas\n"
    )


def _make_apple_card_csv():
    return (
        "Transaction Date,Clearing Date,Description,Merchant,Category,Type,Amount (USD)\n"
        "03/15/2025,03/16/2025,Purchase,Starbucks,Food,Purchase,5.00\n"
        "03/16/2025,03/17/2025,Payment,,Payments,Payment,500.00\n"
        "03/17/2025,03/18/2025,Refund,Store A,Shopping,Purchase,-10.00\n"
    )


def _make_capital_one_csv():
    return (
        "Transaction Date,Posted Date,Card No.,Description,Category,Debit,Credit\n"
        "2025-03-15,2025-03-16,1234,STORE A,Shopping,55.00,\n"
    )


def _make_citi_csv():
    return (
        "Account Summary\n"
        "Total Balance: $1234.56\n"
        "Status,Date,Description,Debit,Credit\n"
        "Cleared,03/15/2025,STORE A,42.00,\n"
    )


def _make_first_midamerica_csv():
    return (
        "Date,Description,Amount,Balance\n"
        "03/01/2025,DEPOSIT,1500.00,5000.00\n"
        "03/10/2025,PURCHASE,-100.00,4900.00\n"
        "03/20/2025,PURCHASE,-50.00,4850.00\n"
    )


def _upload_file(client, filename, content):
    return client.post(
        "/api/upload",
        files=[("files", (filename, io.BytesIO(content.encode("utf-8")), "text/csv"))],
    )


class TestUploadHappyPath:
    def test_upload_chase_csv(self, client, db):
        csv = _make_chase_csv()
        resp = _upload_file(client, "Chase1234_Activity.csv", csv)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["account"] == "Chase Prime Visa"
        assert data[0]["imported"] == 3
        assert data[0]["month"] == 3
        assert data[0]["year"] == 2025

        # Verify DB state
        account = db.query(Account).filter(Account.name == "Chase Prime Visa").first()
        assert account is not None
        assert account.account_type == "credit_card"
        assert db.query(Statement).filter(Statement.account_id == account.id).count() == 1
        assert db.query(Transaction).filter(Transaction.account_id == account.id).count() == 3

    def test_upload_discover_csv(self, client, db):
        resp = _upload_file(client, "Discover-Statement.csv", _make_discover_csv())
        assert resp.status_code == 200
        data = resp.json()
        assert data[0]["account"] == "Discover"
        assert data[0]["imported"] == 2

    def test_upload_apple_card_csv(self, client, db):
        resp = _upload_file(client, "Apple Card Transactions.csv", _make_apple_card_csv())
        assert resp.status_code == 200
        data = resp.json()
        assert data[0]["account"] == "Apple Card"
        # Payment skipped, charge + refund imported
        assert data[0]["imported"] == 2

    def test_upload_capital_one_csv(self, client, db):
        resp = _upload_file(client, "transactions.csv", _make_capital_one_csv())
        assert resp.status_code == 200
        data = resp.json()
        assert data[0]["account"] == "Capital One Savor"
        assert data[0]["imported"] == 1

    def test_upload_citi_csv_with_preamble(self, client, db):
        resp = _upload_file(client, "Citi-Activity.csv", _make_citi_csv())
        assert resp.status_code == 200
        data = resp.json()
        assert data[0]["account"] == "Citi"
        assert data[0]["imported"] == 1

    def test_upload_first_midamerica_with_balance(self, client, db):
        resp = _upload_file(client, "midamerica_checking.csv", _make_first_midamerica_csv())
        assert resp.status_code == 200
        data = resp.json()
        assert data[0]["account"] == "1st MidAmerica CU"
        assert data[0]["imported"] == 3

        stmt = db.query(Statement).first()
        assert stmt.starting_balance == 5000.0
        assert stmt.ending_balance == 4850.0

    def test_upload_multiple_files(self, client, db):
        resp = client.post(
            "/api/upload",
            files=[
                ("files", ("Chase1234_Activity.csv", io.BytesIO(_make_chase_csv().encode()), "text/csv")),
                ("files", ("Discover-Statement.csv", io.BytesIO(_make_discover_csv().encode()), "text/csv")),
            ],
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        accounts = {d["account"] for d in data}
        assert "Chase Prime Visa" in accounts
        assert "Discover" in accounts

    def test_duplicate_upload_skips(self, client, db):
        csv = _make_chase_csv()
        _upload_file(client, "Chase1234_Activity.csv", csv)
        resp = _upload_file(client, "Chase1234_Activity.csv", csv)
        assert resp.status_code == 200
        data = resp.json()
        assert data[0]["imported"] == 0
        assert data[0]["skipped_duplicates"] == 3

        # Total in DB should still be 3
        count = db.query(Transaction).count()
        assert count == 3

    def test_account_reused(self, client, db):
        csv = _make_chase_csv()
        _upload_file(client, "Chase1234_Activity.csv", csv)
        accounts = db.query(Account).filter(Account.name == "Chase Prime Visa").count()
        assert accounts == 1

        # Upload new file (different rows to avoid dedup)
        csv2 = _make_chase_csv([
            ("04/15/2025", "NEW STORE", "Shopping", "Sale", "-10.00"),
        ])
        _upload_file(client, "Chase1234_Activity_Apr.csv", csv2)
        accounts = db.query(Account).filter(Account.name == "Chase Prime Visa").count()
        assert accounts == 1


class TestUploadEdgeCases:
    def test_empty_csv_returns_400(self, client):
        csv = "Transaction Date,Post Date,Description,Category,Type,Amount\n"
        resp = _upload_file(client, "Chase1234_Activity.csv", csv)
        assert resp.status_code == 400
        assert "No transactions" in resp.json()["detail"]

    def test_unrecognized_file_returns_400(self, client):
        csv = "Col1,Col2,Col3\nval1,val2,val3\n"
        resp = _upload_file(client, "random_file.csv", csv)
        assert resp.status_code == 400
        assert "random_file.csv" in resp.json()["detail"]

    def test_internal_transfer_auto_excluded(self, client, db):
        csv = (
            "Date,Description,Amount,Balance\n"
            "03/15/2025,Chase Card Payment,-200.00,4800.00\n"
            "03/16/2025,GROCERY STORE,-50.00,4750.00\n"
        )
        resp = _upload_file(client, "midamerica_checking.csv", csv)
        assert resp.status_code == 200

        txns = db.query(Transaction).all()
        transfer_txn = [t for t in txns if "Chase Card" in t.raw_description][0]
        assert transfer_txn.is_excluded is True
        assert transfer_txn.category == "Internal Transfer"

        grocery_txn = [t for t in txns if "GROCERY" in t.raw_description][0]
        assert grocery_txn.is_excluded is False
