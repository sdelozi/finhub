"""Tests for category rules endpoints."""
import pytest
from datetime import datetime
from models import UserCategoryRule


class TestCategoryRules:
    def test_empty_rules(self, client):
        resp = client.get("/api/settings/category-rules")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_get_rules_with_data(self, client, db):
        db.add(UserCategoryRule(
            merchant_pattern="starbucks", category="Restaurants",
            created_at=datetime(2025, 3, 1),
        ))
        db.add(UserCategoryRule(
            merchant_pattern="walgreens", category="Pharmacy",
            created_at=datetime(2025, 3, 2),
        ))
        db.flush()

        resp = client.get("/api/settings/category-rules")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        # Descending by created_at
        assert data[0]["merchant_pattern"] == "walgreens"
        assert data[1]["merchant_pattern"] == "starbucks"

        # Check fields
        for rule in data:
            assert "id" in rule
            assert "merchant_pattern" in rule
            assert "category" in rule
            assert "created_at" in rule

    def test_delete_rule(self, client, db):
        rule = UserCategoryRule(
            merchant_pattern="starbucks", category="Restaurants",
        )
        db.add(rule)
        db.flush()

        resp = client.delete(f"/api/settings/category-rules/{rule.id}")
        assert resp.status_code == 200
        assert resp.json() == {"ok": True}

        assert db.query(UserCategoryRule).count() == 0

    def test_delete_nonexistent(self, client):
        resp = client.delete("/api/settings/category-rules/99999")
        assert resp.status_code == 404

    def test_rule_created_via_patch(self, client, db, sample_transactions):
        txn = sample_transactions[0]
        client.patch(
            f"/api/transactions/{txn.id}",
            json={"category": "Gas"},
        )

        resp = client.get("/api/settings/category-rules")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 1
        assert any(r["category"] == "Gas" for r in data)


class TestCategoriesList:
    def test_get_categories(self, client):
        resp = client.get("/api/categories")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 17
        assert "Misc" in data
        assert "Internal Transfer" in data
