"""Tests for Discover CSV parser."""
import pytest
from parsers.discover import parse


class TestDiscoverParserHappyPath:
    def test_single_charge(self):
        csv = (
            "Trans. Date,Post Date,Description,Amount,Category\n"
            "03/15/2025,03/16/2025,KROGER #0042,29.99,Supermarkets\n"
        )
        rows, start, end = parse(csv)
        assert len(rows) == 1
        assert rows[0]["amount"] == -29.99
        assert rows[0]["transaction_type"] == "charge"
        assert start is None
        assert end is None

    def test_credit_payment(self):
        csv = (
            "Trans. Date,Post Date,Description,Amount,Category\n"
            "03/15/2025,03/16/2025,PAYMENT RECEIVED,-100.00,Payments\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 1
        assert rows[0]["amount"] == 100.0
        assert rows[0]["transaction_type"] == "payment"

    def test_category_populated(self):
        csv = (
            "Trans. Date,Post Date,Description,Amount,Category\n"
            "03/15/2025,03/16/2025,KROGER,29.99,Supermarkets\n"
        )
        rows, _, _ = parse(csv)
        assert rows[0]["original_institution_category"] == "Supermarkets"

    def test_multiple_rows_mixed(self):
        csv = (
            "Trans. Date,Post Date,Description,Amount,Category\n"
            "03/01/2025,03/02/2025,STORE A,10.00,Retail\n"
            "03/05/2025,03/06/2025,STORE B,20.00,Retail\n"
            "03/10/2025,03/11/2025,PAYMENT,-50.00,Payments\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 3
        assert rows[0]["amount"] == -10.0
        assert rows[1]["amount"] == -20.0
        assert rows[2]["amount"] == 50.0


class TestDiscoverParserEdgeCases:
    def test_zero_amount_skipped(self):
        csv = (
            "Trans. Date,Post Date,Description,Amount,Category\n"
            "03/15/2025,03/16/2025,STORE A,0,Retail\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 0

    def test_blank_amount_skipped(self):
        csv = (
            "Trans. Date,Post Date,Description,Amount,Category\n"
            "03/15/2025,03/16/2025,STORE A,,Retail\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 0

    def test_whitespace_in_description(self):
        csv = (
            "Trans. Date,Post Date,Description,Amount,Category\n"
            "03/15/2025,03/16/2025,  STORE   A  ,10.00,Retail\n"
        )
        rows, _, _ = parse(csv)
        assert rows[0]["display_name"] == "STORE A"

    def test_trans_date_column_with_period(self):
        csv = (
            "Trans. Date,Post Date,Description,Amount,Category\n"
            "03/15/2025,03/16/2025,STORE A,10.00,Retail\n"
        )
        rows, _, _ = parse(csv)
        assert rows[0]["date"].month == 3
        assert rows[0]["date"].day == 15

    def test_all_credits(self):
        csv = (
            "Trans. Date,Post Date,Description,Amount,Category\n"
            "03/01/2025,03/02/2025,CREDIT A,-50.00,Payments\n"
            "03/05/2025,03/06/2025,CREDIT B,-30.00,Payments\n"
        )
        rows, _, _ = parse(csv)
        assert all(r["amount"] > 0 for r in rows)
