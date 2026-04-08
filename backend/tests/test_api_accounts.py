"""Tests for GET /api/accounts endpoint."""
import pytest
from models import Account


class TestAccounts:
    def test_empty_accounts(self, client):
        resp = client.get("/api/accounts")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_with_accounts(self, client, db):
        db.add(Account(name="Chase Prime Visa", account_type="credit_card"))
        db.add(Account(name="1st MidAmerica CU", account_type="bank_account"))
        db.add(Account(name="Discover", account_type="credit_card"))
        db.flush()

        resp = client.get("/api/accounts")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 3
        # Sorted by name
        names = [a["name"] for a in data]
        assert names == sorted(names)

    def test_account_fields(self, client, db):
        db.add(Account(name="Chase Prime Visa", account_type="credit_card"))
        db.flush()

        resp = client.get("/api/accounts")
        data = resp.json()
        account = data[0]
        assert "id" in account
        assert "name" in account
        assert "account_type" in account
        assert "last_imported" in account
        assert account["last_imported"] is None
