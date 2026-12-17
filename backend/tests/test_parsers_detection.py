"""Tests for parser detection logic (parsers/__init__.py)."""
import pytest
from datetime import date
from unittest.mock import patch, MagicMock

from parsers import (
    _detect_account_by_headers,
    _decode_bytes,
    detect_and_parse,
)


class TestDetectAccountByHeaders:
    def test_discover_headers(self):
        text = "Trans. Date,Post Date,Description,Amount,Category\nrow"
        assert _detect_account_by_headers(text) == "Discover"

    def test_capital_one_headers(self):
        text = "Transaction Date,Posted Date,Card No.,Description,Category,Debit,Credit\nrow"
        assert _detect_account_by_headers(text) == "Capital One Savor"

    def test_chase_apple_citi_csv_headers_not_detected(self):
        assert _detect_account_by_headers("Transaction Date,Post Date,Description,Category,Type,Amount\nrow") is None
        assert _detect_account_by_headers("Transaction Date,Clearing Date,Description,Merchant,Category,Type,Amount (USD)\nrow") is None
        assert _detect_account_by_headers("Status,Date,Description,Debit,Credit\nrow") is None

    def test_unknown_headers(self):
        text = "Col1,Col2,Col3\nrow"
        assert _detect_account_by_headers(text) is None


class TestDecodeBytes:
    def test_utf8_bytes(self):
        text = "Hello World"
        result = _decode_bytes(text.encode("utf-8"))
        assert result == text

    def test_latin1_bytes(self):
        text = "Café Résumé señor"
        raw = text.encode("latin-1")
        result = _decode_bytes(raw)
        assert "Caf" in result
        # chardet may detect windows-1252 or latin-1, both should decode fine

    def test_bom_bytes(self):
        text = "\ufeffHello"
        raw = text.encode("utf-8-sig")
        result = _decode_bytes(raw)
        assert "Hello" in result


class TestDetectAndParse:
    @patch("ofxparse.OfxParser.parse")
    def test_ofx_file_detected(self, mock_parse):
        mock_txn = MagicMock()
        mock_txn.amount = -50.0
        mock_txn.name = "PURCHASE"
        mock_txn.memo = ""
        mock_txn.date = MagicMock()
        mock_txn.date.date.return_value = date(2025, 3, 15)
        mock_stmt = MagicMock()
        mock_stmt.transactions = [mock_txn]
        mock_stmt.balance = 1000.0
        mock_ofx = MagicMock()
        mock_ofx.account.statement = mock_stmt
        mock_parse.return_value = mock_ofx

        account, rows, start, end = detect_and_parse("statement.ofx", b"fake")
        assert account == "1st MidAmerica CU"

    @patch("ofxparse.OfxParser.parse")
    def test_qfx_file_detected(self, mock_parse):
        mock_txn = MagicMock()
        mock_txn.amount = -25.0
        mock_txn.name = "TEST"
        mock_txn.memo = ""
        mock_txn.date = MagicMock()
        mock_txn.date.date.return_value = date(2025, 3, 15)
        mock_stmt = MagicMock()
        mock_stmt.transactions = [mock_txn]
        mock_stmt.balance = None
        mock_ofx = MagicMock()
        mock_ofx.account.statement = mock_stmt
        mock_parse.return_value = mock_ofx

        account, rows, start, end = detect_and_parse("statement.qfx", b"fake")
        assert account == "1st MidAmerica CU"

    def test_undetectable_file_raises(self):
        csv = "Col1,Col2,Col3\nval1,val2,val3\n"
        with pytest.raises(ValueError, match="random_file.csv"):
            detect_and_parse("random_file.csv", csv.encode("utf-8"))

    def test_capital_one_detected_by_headers(self):
        csv = (
            "Transaction Date,Posted Date,Card No.,Description,Category,Debit,Credit\n"
            "2025-03-15,2025-03-16,1234,STORE,Shopping,55.00,\n"
        )
        # generic filename → falls back to header detection
        account, rows, start, end = detect_and_parse("transactions.csv", csv.encode("utf-8"))
        assert account == "Capital One Savor"
        assert len(rows) == 1

    def test_pdf_file_routes_to_first_midamerica_pdf_parser(self):
        from unittest.mock import MagicMock as _MagicMock

        page_text = (
            "Statement For: 03/01/2025 - 03/31/2025\n"
            "Beginning Balance $5.00-\n"
            "Ending Balance $5.00-\n"
            "Interest Checking Beginning Balance $3,000.00-\n"
            "1 Total Deposits for $1,500.00-\n"
            "0 Total Withdrawals for $0.00-\n"
            "Ending Balance $4,500.00-\n"
            "Interest Checking Transaction Detail\n"
            "Date Transaction Description Amount- Balance-\n"
            "03/10 Deposit ACH Payroll $1,500.00- $4,500.00-\n"
        )
        mock_pdf = _MagicMock()
        mock_page = _MagicMock()
        mock_page.extract_text.return_value = page_text
        mock_pdf.pages = [mock_page]
        mock_pdf.__enter__ = lambda s: s
        mock_pdf.__exit__ = _MagicMock(return_value=False)

        with patch("pdfplumber.open", return_value=mock_pdf):
            account, rows, start, end = detect_and_parse("statement.pdf", b"fake pdf bytes")

        assert account == "1st MidAmerica CU"
        assert len(rows) >= 1
        assert start is not None
