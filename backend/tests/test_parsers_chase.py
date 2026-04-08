"""Tests for Chase CSV parser."""
import pytest
from parsers.chase import parse, _clean


class TestChaseParserHappyPath:
    def test_single_charge(self):
        csv = (
            "Transaction Date,Post Date,Description,Category,Type,Amount\n"
            "03/15/2025,03/16/2025,STARBUCKS STORE 123,Food & Drink,Sale,-42.50\n"
        )
        rows, start, end = parse(csv)
        assert len(rows) == 1
        assert rows[0]["amount"] == -42.50
        assert rows[0]["transaction_type"] == "charge"
        assert rows[0]["date"].year == 2025
        assert rows[0]["date"].month == 3
        assert rows[0]["date"].day == 15
        assert rows[0]["display_name"] == rows[0]["raw_description"]
        assert start is None
        assert end is None

    def test_payment_credit(self):
        csv = (
            "Transaction Date,Post Date,Description,Category,Type,Amount\n"
            "03/15/2025,03/16/2025,PAYMENT THANK YOU,,Payment,150.00\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 1
        assert rows[0]["amount"] == 150.0
        assert rows[0]["transaction_type"] == "payment"

    def test_positive_non_payment_is_refund(self):
        csv = (
            "Transaction Date,Post Date,Description,Category,Type,Amount\n"
            "03/15/2025,03/16/2025,STORE RETURN,,Return,25.00\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 1
        assert rows[0]["amount"] == 25.0
        assert rows[0]["transaction_type"] == "refund"

    def test_multiple_rows_different_dates(self):
        csv = (
            "Transaction Date,Post Date,Description,Category,Type,Amount\n"
            "03/01/2025,03/02/2025,STORE A,Shopping,Sale,-10.00\n"
            "03/15/2025,03/16/2025,STORE B,Shopping,Sale,-20.00\n"
            "04/01/2025,04/02/2025,STORE C,Shopping,Sale,-30.00\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 3
        assert rows[0]["date"].month == 3
        assert rows[2]["date"].month == 4

    def test_category_present(self):
        csv = (
            "Transaction Date,Post Date,Description,Category,Type,Amount\n"
            "03/15/2025,03/16/2025,STARBUCKS,Food & Drink,Sale,-5.00\n"
        )
        rows, _, _ = parse(csv)
        assert rows[0]["original_institution_category"] == "Food & Drink"

    def test_category_empty(self):
        csv = (
            "Transaction Date,Post Date,Description,Category,Type,Amount\n"
            "03/15/2025,03/16/2025,PAYMENT THANK YOU,,Payment,150.00\n"
        )
        rows, _, _ = parse(csv)
        assert rows[0]["original_institution_category"] is None


class TestChaseParserEdgeCases:
    def test_blank_amount_skipped(self):
        csv = (
            "Transaction Date,Post Date,Description,Category,Type,Amount\n"
            "03/15/2025,03/16/2025,STORE A,Shopping,Sale,\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 0

    def test_zero_amount_skipped(self):
        csv = (
            "Transaction Date,Post Date,Description,Category,Type,Amount\n"
            "03/15/2025,03/16/2025,STORE A,Shopping,Sale,0.00\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 0

    def test_description_whitespace_collapsed(self):
        csv = (
            "Transaction Date,Post Date,Description,Category,Type,Amount\n"
            "03/15/2025,03/16/2025,  STORE   A   B  ,Shopping,Sale,-10.00\n"
        )
        rows, _, _ = parse(csv)
        assert rows[0]["display_name"] == "STORE A B"

    def test_crlf_line_endings(self):
        csv = (
            "Transaction Date,Post Date,Description,Category,Type,Amount\r\n"
            "03/15/2025,03/16/2025,STORE A,Shopping,Sale,-10.00\r\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 1
        assert "\r" not in rows[0]["raw_description"]

    def test_bom_character(self):
        # BOM at start of CSV can cause DictReader to prefix the first column name.
        # In practice, BOM is handled upstream by _decode_bytes in parsers/__init__.py
        # so this test verifies the end-to-end detection path handles it.
        csv_text = (
            "Transaction Date,Post Date,Description,Category,Type,Amount\n"
            "03/15/2025,03/16/2025,STORE A,Shopping,Sale,-10.00\n"
        )
        from parsers import detect_and_parse
        # Encode with utf-8-sig to prepend BOM bytes; chardet detects UTF-8-SIG and strips it
        raw = csv_text.encode("utf-8-sig")
        account, rows, _, _ = detect_and_parse("Chase1234_Activity.csv", raw)
        assert len(rows) == 1
        assert account == "Chase Prime Visa"

    def test_header_only_csv(self):
        csv = "Transaction Date,Post Date,Description,Category,Type,Amount\n"
        rows, _, _ = parse(csv)
        assert len(rows) == 0

    def test_extra_unknown_columns(self):
        csv = (
            "Transaction Date,Post Date,Description,Category,Type,Amount,ExtraCol\n"
            "03/15/2025,03/16/2025,STORE A,Shopping,Sale,-10.00,extra_value\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 1
        assert rows[0]["amount"] == -10.00


class TestCleanFunction:
    def test_clean_strips_and_collapses(self):
        assert _clean("  hello   world  ") == "hello world"

    def test_clean_empty_string(self):
        assert _clean("") == ""
