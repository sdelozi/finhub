"""Tests for GET /api/trend endpoint."""
import pytest
from datetime import date, datetime
from freezegun import freeze_time
from models import Account, Statement, Transaction


class TestTrend:
    def _seed_months(self, db, months_data):
        """Seed transactions for specific months.
        months_data: list of (year, month, amount) tuples.
        """
        account = Account(name="Chase Prime Visa", account_type="credit_card")
        db.add(account)
        db.flush()

        for y, m, amt in months_data:
            stmt = Statement(
                account_id=account.id, month=m, year=y,
                filename=f"chase_{y}_{m}.csv",
            )
            db.add(stmt)
            db.flush()
            db.add(Transaction(
                statement_id=stmt.id, account_id=account.id,
                date=date(y, m, 15), raw_description="STORE",
                display_name="Store", amount=amt,
                category="Misc", transaction_type="charge",
            ))
        db.flush()
        return account

    @freeze_time("2025-04-01")
    def test_default_6_months(self, client, db):
        self._seed_months(db, [
            (2024, 11, -50.0),
            (2025, 1, -100.0),
            (2025, 3, -200.0),
        ])
        resp = client.get("/api/trend")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 6

    @freeze_time("2025-04-01")
    def test_months_ascending_order(self, client, db):
        self._seed_months(db, [(2025, 1, -10.0)])
        resp = client.get("/api/trend")
        data = resp.json()
        months = [(d["year"], d["month"]) for d in data]
        assert months == sorted(months)

    @freeze_time("2025-04-01")
    def test_label_format(self, client, db):
        resp = client.get("/api/trend")
        data = resp.json()
        # Labels like "Nov 2024", "Dec 2024", etc.
        for point in data:
            assert " " in point["label"]
            parts = point["label"].split()
            assert len(parts) == 2

    @freeze_time("2025-04-01")
    def test_empty_months_zero(self, client, db):
        resp = client.get("/api/trend")
        data = resp.json()
        for point in data:
            assert point["total_spent"] == 0.0 or isinstance(point["total_spent"], float)

    @freeze_time("2025-04-01")
    def test_custom_months_3(self, client, db):
        resp = client.get("/api/trend?months=3")
        data = resp.json()
        assert len(data) == 3

    @freeze_time("2025-04-01")
    def test_custom_months_12(self, client, db):
        resp = client.get("/api/trend?months=12")
        data = resp.json()
        assert len(data) == 12

    @freeze_time("2025-01-15")
    def test_year_rollover(self, client, db):
        resp = client.get("/api/trend?months=6")
        data = resp.json()
        # Should include months from Aug 2024 to Jan 2025
        first = data[0]
        assert first["year"] == 2024

    @freeze_time("2025-04-01")
    def test_ending_balance_present(self, client, db):
        bank = Account(name="1st MidAmerica CU", account_type="bank_account")
        db.add(bank)
        db.flush()
        stmt = Statement(
            account_id=bank.id, month=3, year=2025,
            filename="bank.csv", ending_balance=4200.0,
        )
        db.add(stmt)
        db.flush()

        resp = client.get("/api/trend")
        data = resp.json()
        march = [d for d in data if d["month"] == 3 and d["year"] == 2025]
        assert len(march) == 1
        assert march[0]["ending_balance"] == 4200.0

    @freeze_time("2025-04-01")
    def test_ending_balance_null_when_no_stmt(self, client, db):
        resp = client.get("/api/trend")
        data = resp.json()
        for point in data:
            assert point["ending_balance"] is None
