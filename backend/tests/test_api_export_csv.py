"""Tests for POST /api/export/csv endpoint."""
import pytest


class TestCsvExport:

    def test_returns_200_with_correct_headers(self, client, sample_account_bank,
                                                sample_account_chase,
                                                sample_statement,
                                                sample_transactions):
        resp = client.post("/api/export/csv", json={"month": 3, "year": 2025})
        assert resp.status_code == 200
        assert "text/csv" in resp.headers["content-type"]
        assert "attachment" in resp.headers["content-disposition"]
        assert "finhub_2025-03.csv" in resp.headers["content-disposition"]

    def test_csv_has_bom(self, client, sample_account_bank,
                          sample_account_chase, sample_statement,
                          sample_transactions):
        resp = client.post("/api/export/csv", json={"month": 3, "year": 2025})
        assert resp.content[:3] == b"\xef\xbb\xbf"

    def test_csv_summary_section(self, client, sample_account_bank,
                                  sample_account_chase, sample_statement,
                                  sample_transactions):
        resp = client.post("/api/export/csv", json={"month": 3, "year": 2025})
        text = resp.content.decode("utf-8-sig")
        assert "Total Spent" in text
        assert "Total Income" in text
        assert "Net" in text

    def test_csv_category_section(self, client, sample_account_bank,
                                   sample_account_chase, sample_statement,
                                   sample_transactions):
        resp = client.post("/api/export/csv", json={"month": 3, "year": 2025})
        text = resp.content.decode("utf-8-sig")
        assert "Category" in text
        assert "Amount" in text
        assert "Restaurants" in text

    def test_csv_big_box_section(self, client, sample_account_bank,
                                  sample_account_chase, sample_statement,
                                  sample_transactions):
        resp = client.post("/api/export/csv", json={"month": 3, "year": 2025})
        text = resp.content.decode("utf-8-sig")
        assert "Amazon" in text
        assert "Walmart" in text

    def test_csv_transactions_section(self, client, sample_account_bank,
                                       sample_account_chase, sample_statement,
                                       sample_transactions):
        resp = client.post("/api/export/csv", json={"month": 3, "year": 2025})
        text = resp.content.decode("utf-8-sig")
        assert "Date" in text
        assert "Merchant" in text
        assert "Starbucks" in text
        assert "Kroger" in text

    def test_excluded_transactions_not_in_csv(self, client, sample_account_bank,
                                                 sample_account_chase,
                                                 sample_statement,
                                                 sample_transactions):
        resp = client.post("/api/export/csv", json={"month": 3, "year": 2025})
        text = resp.content.decode("utf-8-sig")
        assert "Chase Card" not in text

    def test_empty_month_returns_csv_not_404(self, client):
        resp = client.post("/api/export/csv", json={"month": 1, "year": 2000})
        assert resp.status_code == 200
        text = resp.content.decode("utf-8-sig")
        assert "FinHub Export" in text

    def test_invalid_body_returns_422(self, client):
        resp = client.post("/api/export/csv", json={"month": "abc", "year": 2025})
        assert resp.status_code == 422
