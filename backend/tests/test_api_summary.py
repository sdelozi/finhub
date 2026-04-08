"""Tests for GET /api/summary endpoint."""
import pytest
from datetime import date, datetime
from models import Account, Statement, Transaction


class TestSummary:
    def _seed_data(self, db):
        """Seed deterministic data for summary tests."""
        # Credit card account
        cc = Account(name="Chase Prime Visa", account_type="credit_card")
        db.add(cc)
        db.flush()

        # Bank account
        bank = Account(name="1st MidAmerica CU", account_type="bank_account")
        db.add(bank)
        db.flush()

        # Statement for bank
        bank_stmt = Statement(
            account_id=bank.id, month=3, year=2025,
            filename="bank.csv",
            starting_balance=5000.0, ending_balance=4200.0,
        )
        db.add(bank_stmt)

        # Statement for credit card
        cc_stmt = Statement(
            account_id=cc.id, month=3, year=2025,
            filename="chase.csv",
        )
        db.add(cc_stmt)
        db.flush()

        txns = [
            Transaction(
                statement_id=cc_stmt.id, account_id=cc.id,
                date=date(2025, 3, 1), raw_description="STARBUCKS",
                display_name="Starbucks", amount=-5.75,
                category="Restaurants", transaction_type="charge",
            ),
            Transaction(
                statement_id=cc_stmt.id, account_id=cc.id,
                date=date(2025, 3, 5), raw_description="WALMART",
                display_name="Walmart", amount=-42.50,
                category="Walmart", transaction_type="charge",
            ),
            Transaction(
                statement_id=bank_stmt.id, account_id=bank.id,
                date=date(2025, 3, 10), raw_description="PAYROLL",
                display_name="Payroll", amount=3000.0,
                category="Extra Income", transaction_type="deposit",
            ),
            Transaction(
                statement_id=cc_stmt.id, account_id=cc.id,
                date=date(2025, 3, 12), raw_description="EXCLUDED TXN",
                display_name="Excluded Txn", amount=-500.0,
                category="Misc", transaction_type="charge",
                is_excluded=True,
            ),
        ]
        for t in txns:
            db.add(t)
        db.flush()
        return cc, bank

    def test_summary_totals(self, client, db):
        self._seed_data(db)
        resp = client.get("/api/summary?month=3&year=2025")
        assert resp.status_code == 200
        data = resp.json()

        # total_spent = -5.75 + -42.50 = -48.25 (excluded not counted)
        assert data["total_spent"] == -48.25
        assert data["total_income"] == 3000.0
        assert data["net"] == round(-48.25 + 3000.0, 2)

    def test_summary_by_category(self, client, db):
        self._seed_data(db)
        resp = client.get("/api/summary?month=3&year=2025")
        data = resp.json()
        assert "Restaurants" in data["by_category"]
        assert "Walmart" in data["by_category"]
        assert data["by_category"]["Restaurants"] == -5.75
        assert data["by_category"]["Walmart"] == -42.50

    def test_summary_big_box_total(self, client, db):
        self._seed_data(db)
        resp = client.get("/api/summary?month=3&year=2025")
        data = resp.json()
        assert data["big_box_total"] == -42.50

    def test_summary_bank_balances(self, client, db):
        self._seed_data(db)
        resp = client.get("/api/summary?month=3&year=2025")
        data = resp.json()
        assert data["starting_balance"] == 5000.0
        assert data["ending_balance"] == 4200.0

    def test_summary_no_bank_statement(self, client, db):
        cc = Account(name="Chase Prime Visa", account_type="credit_card")
        db.add(cc)
        db.flush()
        stmt = Statement(account_id=cc.id, month=3, year=2025, filename="x.csv")
        db.add(stmt)
        db.flush()
        db.add(Transaction(
            statement_id=stmt.id, account_id=cc.id,
            date=date(2025, 3, 1), raw_description="X",
            display_name="X", amount=-10.0,
            category="Misc", transaction_type="charge",
        ))
        db.flush()
        resp = client.get("/api/summary?month=3&year=2025")
        data = resp.json()
        assert data["starting_balance"] is None
        assert data["ending_balance"] is None

    def test_excluded_not_in_totals(self, client, db):
        self._seed_data(db)
        resp = client.get("/api/summary?month=3&year=2025")
        data = resp.json()
        # $500 excluded txn must NOT appear
        assert data["total_spent"] == -48.25

    def test_missing_accounts(self, client, db):
        cc, bank = self._seed_data(db)
        # Add third account with no transactions
        extra = Account(name="Discover", account_type="credit_card")
        db.add(extra)
        db.flush()

        resp = client.get("/api/summary?month=3&year=2025")
        data = resp.json()
        assert "Discover" in data["missing_accounts"]

    def test_zero_transactions_month(self, client, db):
        resp = client.get("/api/summary?month=1&year=2020")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_spent"] == 0.0
        assert data["total_income"] == 0.0
        assert data["net"] == 0.0
        assert data["by_category"] == {}
