"""Tests for Apple Card CSV parser."""
import pytest
from parsers.apple_card import parse


class TestAppleCardParserHappyPath:
    def test_normal_charge_uses_merchant(self):
        csv = (
            "Transaction Date,Clearing Date,Description,Merchant,Category,Type,Amount (USD)\n"
            "03/15/2025,03/16/2025,Apple Store Purchase,Apple Store,Shopping,Purchase,15.00\n"
        )
        rows, start, end = parse(csv)
        assert len(rows) == 1
        assert rows[0]["display_name"] == "Apple Store"
        assert rows[0]["raw_description"] == "Apple Store Purchase"
        assert rows[0]["amount"] == -15.00
        assert rows[0]["transaction_type"] == "charge"
        assert start is None
        assert end is None

    def test_refund_row(self):
        csv = (
            "Transaction Date,Clearing Date,Description,Merchant,Category,Type,Amount (USD)\n"
            "03/15/2025,03/16/2025,Refund,Store X,Shopping,Purchase,-10.00\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 1
        assert rows[0]["amount"] == 10.00
        assert rows[0]["transaction_type"] == "refund"

    def test_payment_row_skipped(self):
        csv = (
            "Transaction Date,Clearing Date,Description,Merchant,Category,Type,Amount (USD)\n"
            "03/15/2025,03/16/2025,Payment,Apple Card,Payments,Payment,500.00\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 0

    def test_merchant_empty_falls_back_to_description(self):
        csv = (
            "Transaction Date,Clearing Date,Description,Merchant,Category,Type,Amount (USD)\n"
            "03/15/2025,03/16/2025,Some Purchase,,Shopping,Purchase,20.00\n"
        )
        rows, _, _ = parse(csv)
        assert rows[0]["display_name"] == "Some Purchase"

    def test_category_populated(self):
        csv = (
            "Transaction Date,Clearing Date,Description,Merchant,Category,Type,Amount (USD)\n"
            "03/15/2025,03/16/2025,Purchase,Apple Store,Shopping,Purchase,10.00\n"
        )
        rows, _, _ = parse(csv)
        assert rows[0]["original_institution_category"] == "Shopping"

    def test_payment_rows_mixed_with_real(self):
        csv = (
            "Transaction Date,Clearing Date,Description,Merchant,Category,Type,Amount (USD)\n"
            "03/01/2025,03/02/2025,Payment,,Payments,Payment,500.00\n"
            "03/05/2025,03/06/2025,Coffee,Starbucks,Food,Purchase,5.00\n"
            "03/10/2025,03/11/2025,Payment,,Payments,Payment,200.00\n"
            "03/15/2025,03/16/2025,Groceries,Whole Foods,Supermarkets,Purchase,85.00\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 2
        assert rows[0]["display_name"] == "Starbucks"
        assert rows[1]["display_name"] == "Whole Foods"


class TestAppleCardParserEdgeCases:
    def test_payment_uppercase_skipped(self):
        csv = (
            "Transaction Date,Clearing Date,Description,Merchant,Category,Type,Amount (USD)\n"
            "03/15/2025,03/16/2025,Payment,,Payments,PAYMENT,500.00\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 0

    def test_blank_amount_skipped(self):
        csv = (
            "Transaction Date,Clearing Date,Description,Merchant,Category,Type,Amount (USD)\n"
            "03/15/2025,03/16/2025,Purchase,Store,,Purchase,\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 0

    def test_both_merchant_and_description_blank(self):
        csv = (
            "Transaction Date,Clearing Date,Description,Merchant,Category,Type,Amount (USD)\n"
            "03/15/2025,03/16/2025,,,Shopping,Purchase,10.00\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 1
        assert rows[0]["display_name"] == ""

    def test_amount_with_whitespace(self):
        csv = (
            "Transaction Date,Clearing Date,Description,Merchant,Category,Type,Amount (USD)\n"
            "03/15/2025,03/16/2025,Purchase,Store,Shopping,Purchase, 10.00 \n"
        )
        rows, _, _ = parse(csv)
        assert rows[0]["amount"] == -10.00
