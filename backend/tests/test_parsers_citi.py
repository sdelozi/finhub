"""Tests for Citi CSV parser."""
import pytest
from parsers.citi import parse, _find_header_line


class TestCitiParserHappyPath:
    def test_normal_charge(self):
        csv = (
            "Status,Date,Description,Debit,Credit\n"
            "Cleared,03/15/2025,STORE A,42.00,\n"
        )
        rows, start, end = parse(csv)
        assert len(rows) == 1
        assert rows[0]["amount"] == -42.0
        assert rows[0]["transaction_type"] == "charge"
        assert start is None
        assert end is None

    def test_payment(self):
        csv = (
            "Status,Date,Description,Debit,Credit\n"
            "Cleared,03/15/2025,PAYMENT,, 500.00\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 1
        assert rows[0]["amount"] == 500.0
        assert rows[0]["transaction_type"] == "payment"

    def test_date_format(self):
        csv = (
            "Status,Date,Description,Debit,Credit\n"
            "Cleared,03/15/2025,STORE,10.00,\n"
        )
        rows, _, _ = parse(csv)
        assert rows[0]["date"].month == 3
        assert rows[0]["date"].day == 15
        assert rows[0]["date"].year == 2025

    def test_no_institution_category(self):
        csv = (
            "Status,Date,Description,Debit,Credit\n"
            "Cleared,03/15/2025,STORE,10.00,\n"
        )
        rows, _, _ = parse(csv)
        assert rows[0]["original_institution_category"] is None


class TestCitiParserEdgeCases:
    def test_multiline_header_preamble(self):
        csv = (
            "Account Summary\n"
            "Total Balance: $1234.56\n"
            "Account Status: Active\n"
            "Status,Date,Description,Debit,Credit\n"
            "Cleared,03/15/2025,STORE A,42.00,\n"
            "Cleared,03/16/2025,STORE B,10.00,\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 2
        assert rows[0]["amount"] == -42.0
        assert rows[1]["amount"] == -10.0

    def test_header_with_status_in_non_header_context(self):
        csv = (
            "Your Account Status: Active\n"
            "Status,Date,Description,Debit,Credit\n"
            "Cleared,03/15/2025,STORE A,42.00,\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 1

    def test_blank_debit_and_credit_skipped(self):
        csv = (
            "Status,Date,Description,Debit,Credit\n"
            "Cleared,03/15/2025,STORE,,\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 0

    def test_debit_wins_when_both_present(self):
        csv = (
            "Status,Date,Description,Debit,Credit\n"
            "Cleared,03/15/2025,STORE,42.00,100.00\n"
        )
        rows, _, _ = parse(csv)
        assert rows[0]["amount"] == -42.0
        assert rows[0]["transaction_type"] == "charge"

    def test_zero_amount_skipped(self):
        csv = (
            "Status,Date,Description,Debit,Credit\n"
            "Cleared,03/15/2025,STORE,0,\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 0

    def test_special_characters_in_description(self):
        csv = (
            "Status,Date,Description,Debit,Credit\n"
            "Cleared,03/15/2025,CAFÉ RÉSUMÉ,42.00,\n"
        )
        rows, _, _ = parse(csv)
        assert rows[0]["display_name"] == "CAFÉ RÉSUMÉ"


class TestFindHeaderLine:
    def test_skips_preamble(self):
        text = (
            "Some account info\n"
            "Balance: $500\n"
            "Status,Date,Description,Debit,Credit\n"
            "Cleared,03/15/2025,STORE,42.00,\n"
        )
        cleaned = _find_header_line(text)
        assert cleaned.startswith("Status,Date,Description")

    def test_no_preamble(self):
        text = "Status,Date,Description,Debit,Credit\nCleared,03/15/2025,STORE,42.00,\n"
        cleaned = _find_header_line(text)
        assert cleaned.startswith("Status,Date,Description")
