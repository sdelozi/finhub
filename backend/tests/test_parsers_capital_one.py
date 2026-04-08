"""Tests for Capital One CSV parser."""
import pytest
from parsers.capital_one import parse


class TestCapitalOneParserHappyPath:
    def test_debit_row(self):
        csv = (
            "Transaction Date,Posted Date,Card No.,Description,Category,Debit,Credit\n"
            "2025-03-15,2025-03-16,1234,STORE A,Shopping,55.00,\n"
        )
        rows, start, end = parse(csv)
        assert len(rows) == 1
        assert rows[0]["amount"] == -55.0
        assert rows[0]["transaction_type"] == "charge"
        assert start is None
        assert end is None

    def test_credit_row(self):
        csv = (
            "Transaction Date,Posted Date,Card No.,Description,Category,Debit,Credit\n"
            "2025-03-15,2025-03-16,1234,PAYMENT,Payments,,200.00\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 1
        assert rows[0]["amount"] == 200.0
        assert rows[0]["transaction_type"] == "payment"

    def test_date_format_yyyy_mm_dd(self):
        csv = (
            "Transaction Date,Posted Date,Card No.,Description,Category,Debit,Credit\n"
            "2025-03-15,2025-03-16,1234,STORE,Shopping,10.00,\n"
        )
        rows, _, _ = parse(csv)
        assert rows[0]["date"].year == 2025
        assert rows[0]["date"].month == 3
        assert rows[0]["date"].day == 15

    def test_category_populated(self):
        csv = (
            "Transaction Date,Posted Date,Card No.,Description,Category,Debit,Credit\n"
            "2025-03-15,2025-03-16,1234,STORE,Dining,10.00,\n"
        )
        rows, _, _ = parse(csv)
        assert rows[0]["original_institution_category"] == "Dining"


class TestCapitalOneParserEdgeCases:
    def test_both_blank_skipped(self):
        csv = (
            "Transaction Date,Posted Date,Card No.,Description,Category,Debit,Credit\n"
            "2025-03-15,2025-03-16,1234,STORE,Shopping,,\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 0

    def test_zero_amount_skipped(self):
        csv = (
            "Transaction Date,Posted Date,Card No.,Description,Category,Debit,Credit\n"
            "2025-03-15,2025-03-16,1234,STORE,Shopping,0,\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 0

    def test_debit_wins_when_both_present(self):
        csv = (
            "Transaction Date,Posted Date,Card No.,Description,Category,Debit,Credit\n"
            "2025-03-15,2025-03-16,1234,STORE,Shopping,55.00,200.00\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 1
        assert rows[0]["amount"] == -55.0
        assert rows[0]["transaction_type"] == "charge"

    def test_description_whitespace(self):
        csv = (
            "Transaction Date,Posted Date,Card No.,Description,Category,Debit,Credit\n"
            "2025-03-15,2025-03-16,1234,  STORE   A  ,Shopping,10.00,\n"
        )
        rows, _, _ = parse(csv)
        assert rows[0]["display_name"] == "STORE A"
