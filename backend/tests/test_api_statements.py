"""Tests for PATCH /api/statements/{id}/balances endpoint."""
import pytest
from datetime import datetime
from models import Account, Statement


class TestStatementBalances:
    def _make_statement(self, db):
        account = Account(name="1st MidAmerica CU", account_type="bank_account")
        db.add(account)
        db.flush()
        stmt = Statement(
            account_id=account.id, month=3, year=2025,
            filename="bank.csv",
            starting_balance=None, ending_balance=None,
        )
        db.add(stmt)
        db.flush()
        return stmt

    def test_update_both_balances(self, client, db):
        stmt = self._make_statement(db)
        resp = client.patch(
            f"/api/statements/{stmt.id}/balances",
            json={"starting_balance": 3000.0, "ending_balance": 2800.0},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["starting_balance"] == 3000.0
        assert data["ending_balance"] == 2800.0

        db.refresh(stmt)
        assert stmt.starting_balance == 3000.0
        assert stmt.ending_balance == 2800.0

    def test_update_only_starting(self, client, db):
        stmt = self._make_statement(db)
        resp = client.patch(
            f"/api/statements/{stmt.id}/balances",
            json={"starting_balance": 3000.0},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["starting_balance"] == 3000.0
        assert data["ending_balance"] is None

    def test_update_only_ending(self, client, db):
        stmt = self._make_statement(db)
        resp = client.patch(
            f"/api/statements/{stmt.id}/balances",
            json={"ending_balance": 2800.0},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["ending_balance"] == 2800.0
        assert data["starting_balance"] is None

    def test_nonexistent_statement(self, client):
        resp = client.patch(
            "/api/statements/99999/balances",
            json={"starting_balance": 1000.0},
        )
        assert resp.status_code == 404

    def test_non_numeric_value(self, client, db):
        stmt = self._make_statement(db)
        resp = client.patch(
            f"/api/statements/{stmt.id}/balances",
            json={"starting_balance": "not_a_number"},
        )
        assert resp.status_code == 422
