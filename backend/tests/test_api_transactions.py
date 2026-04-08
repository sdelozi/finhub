"""Tests for GET/PATCH /api/transactions endpoints."""
import pytest
from models import Transaction, UserCategoryRule


class TestGetTransactions:
    def test_no_filters(self, client, sample_transactions):
        resp = client.get("/api/transactions?show_excluded=true")
        assert resp.status_code == 200
        data = resp.json()
        assert "items" in data
        assert "total" in data
        assert "pages" in data
        assert len(data["items"]) == 5

    def test_filter_by_month_year(self, client, sample_transactions):
        resp = client.get("/api/transactions?month=3&year=2025&show_excluded=true")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 5

    def test_filter_by_account_id(self, client, sample_transactions, sample_account_chase):
        resp = client.get(
            f"/api/transactions?account_id={sample_account_chase.id}&show_excluded=true"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 5

    def test_filter_by_category(self, client, sample_transactions):
        resp = client.get("/api/transactions?category=Grocery")
        assert resp.status_code == 200
        data = resp.json()
        assert all(item["category"] == "Grocery" for item in data["items"])

    def test_search_case_insensitive(self, client, sample_transactions):
        resp = client.get("/api/transactions?search=starbucks")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        assert "starbucks" in data["items"][0]["display_name"].lower()

    def test_show_excluded_true(self, client, sample_transactions):
        resp = client.get("/api/transactions?show_excluded=true")
        assert resp.status_code == 200
        data = resp.json()
        excluded = [i for i in data["items"] if i["is_excluded"]]
        assert len(excluded) >= 1

    def test_show_excluded_false_default(self, client, sample_transactions):
        resp = client.get("/api/transactions")
        assert resp.status_code == 200
        data = resp.json()
        excluded = [i for i in data["items"] if i["is_excluded"]]
        assert len(excluded) == 0

    def test_pagination(self, client, sample_transactions):
        resp = client.get("/api/transactions?page=1&page_size=2&show_excluded=true")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["items"]) == 2
        assert data["pages"] == 3  # 5 items / 2 per page = 3 pages

    def test_page_beyond_data(self, client, sample_transactions):
        resp = client.get("/api/transactions?page=999")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["items"]) == 0

    def test_all_filters_combined(self, client, sample_transactions, sample_account_chase):
        resp = client.get(
            f"/api/transactions?month=3&year=2025&account_id={sample_account_chase.id}"
            "&category=Restaurants&search=starbucks"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1

    def test_search_no_match(self, client, sample_transactions):
        resp = client.get("/api/transactions?search=zzzzzzzzz")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["items"]) == 0

    def test_page_size_200(self, client, sample_transactions):
        resp = client.get("/api/transactions?page_size=200&show_excluded=true")
        assert resp.status_code == 200


class TestPatchTransaction:
    def test_change_category(self, client, db, sample_transactions):
        txn = sample_transactions[0]
        resp = client.patch(
            f"/api/transactions/{txn.id}",
            json={"category": "Misc"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["category"] == "Misc"
        assert data["category_override"] is True

        # User rule created
        rule = db.query(UserCategoryRule).first()
        assert rule is not None
        assert rule.category == "Misc"

    def test_change_display_name(self, client, sample_transactions):
        txn = sample_transactions[0]
        resp = client.patch(
            f"/api/transactions/{txn.id}",
            json={"display_name": "My Starbucks"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["display_name"] == "My Starbucks"
        assert data["category_override"] is False  # not changed via category

    def test_set_notes(self, client, sample_transactions):
        txn = sample_transactions[0]
        resp = client.patch(
            f"/api/transactions/{txn.id}",
            json={"notes": "Test note"},
        )
        assert resp.status_code == 200
        assert resp.json()["notes"] == "Test note"

    def test_set_excluded(self, client, sample_transactions):
        txn = sample_transactions[0]
        resp = client.patch(
            f"/api/transactions/{txn.id}",
            json={"is_excluded": True},
        )
        assert resp.status_code == 200
        assert resp.json()["is_excluded"] is True

    def test_patch_nonexistent(self, client):
        resp = client.patch(
            "/api/transactions/99999",
            json={"category": "Misc"},
        )
        assert resp.status_code == 404

    def test_patch_same_category(self, client, db, sample_transactions):
        txn = sample_transactions[0]
        resp = client.patch(
            f"/api/transactions/{txn.id}",
            json={"category": "Restaurants"},
        )
        assert resp.status_code == 200
        assert resp.json()["category_override"] is True

    def test_multiple_patches_upsert_rule(self, client, db, sample_transactions):
        txn = sample_transactions[0]
        client.patch(f"/api/transactions/{txn.id}", json={"category": "Gas"})
        client.patch(f"/api/transactions/{txn.id}", json={"category": "Retail"})

        rules = db.query(UserCategoryRule).all()
        # Should have only one rule for this pattern (upserted)
        pattern = txn.display_name.lower().strip()
        matching = [r for r in rules if r.merchant_pattern == pattern]
        assert len(matching) == 1
        assert matching[0].category == "Retail"
