"""Tests for 1st MidAmerica Credit Union CSV/OFX parser."""
import pytest
from unittest.mock import patch, MagicMock
from datetime import datetime, date

from parsers.first_midamerica import parse, _parse_csv


class TestFirstMidamericaCsvHappyPath:
    def test_deposit_row(self):
        csv = (
            "Date,Description,Amount,Balance\n"
            "03/15/2025,PAYROLL DEPOSIT,1500.00,5000.00\n"
        )
        rows, start, end = parse(csv)
        assert len(rows) == 1
        assert rows[0]["amount"] == 1500.0
        assert rows[0]["transaction_type"] == "deposit"

    def test_withdrawal_row(self):
        csv = (
            "Date,Description,Amount,Balance\n"
            "03/15/2025,DEBIT CARD PURCHASE,-42.50,4957.50\n"
        )
        rows, start, end = parse(csv)
        assert len(rows) == 1
        assert rows[0]["amount"] == -42.5
        assert rows[0]["transaction_type"] == "charge"

    def test_balance_column_present(self):
        csv = (
            "Date,Description,Amount,Balance\n"
            "03/01/2025,DEPOSIT,1500.00,5000.00\n"
            "03/10/2025,PURCHASE,-100.00,4900.00\n"
            "03/20/2025,PURCHASE,-700.00,4200.00\n"
        )
        rows, start, end = parse(csv)
        assert start == 5000.0
        assert end == 4200.0

    def test_no_balance_column(self):
        csv = (
            "Date,Description,Amount\n"
            "03/15/2025,DEPOSIT,1500.00\n"
        )
        rows, start, end = parse(csv)
        assert start is None
        assert end is None

    def test_mixed_transactions(self):
        csv = (
            "Date,Description,Amount,Balance\n"
            "03/01/2025,DEPOSIT,1500.00,5000.00\n"
            "03/05/2025,PURCHASE,-50.00,4950.00\n"
            "03/10/2025,PURCHASE,-100.00,4850.00\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 3


class TestFirstMidamericaCsvEdgeCases:
    def test_blank_amount_skipped(self):
        csv = (
            "Date,Description,Amount,Balance\n"
            "03/15/2025,SOMETHING,,5000.00\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 0

    def test_zero_amount_skipped(self):
        csv = (
            "Date,Description,Amount,Balance\n"
            "03/15/2025,SOMETHING,0,5000.00\n"
        )
        rows, _, _ = parse(csv)
        assert len(rows) == 0

    def test_blank_balance_not_counted(self):
        csv = (
            "Date,Description,Amount,Balance\n"
            "03/01/2025,DEPOSIT,1500.00,\n"
            "03/10/2025,PURCHASE,-100.00,4900.00\n"
        )
        rows, start, end = parse(csv)
        # first_balance = 4900.0 (first non-blank), last_balance = 4900.0
        assert start == 4900.0
        assert end == 4900.0

    def test_single_row_csv(self):
        csv = (
            "Date,Description,Amount,Balance\n"
            "03/15/2025,PURCHASE,-50.00,4950.00\n"
        )
        rows, start, end = parse(csv)
        assert len(rows) == 1
        assert start == 4950.0
        assert end == 4950.0

    def test_all_withdrawals(self):
        csv = (
            "Date,Description,Amount\n"
            "03/01/2025,PURCHASE A,-50.00\n"
            "03/02/2025,PURCHASE B,-30.00\n"
        )
        rows, _, _ = parse(csv)
        assert all(r["amount"] < 0 for r in rows)


class TestFirstMidamericaOfxHappyPath:
    def _make_mock_ofx(self, transactions, balance=None):
        mock_ofx = MagicMock()
        mock_stmt = MagicMock()
        mock_stmt.transactions = transactions
        if balance is not None:
            mock_stmt.balance = balance
        else:
            mock_stmt.balance = None
        mock_ofx.account.statement = mock_stmt
        return mock_ofx

    def _make_mock_txn(self, amount, name="", memo="", dt=None):
        txn = MagicMock()
        txn.amount = amount
        txn.name = name
        txn.memo = memo
        txn.date = dt or datetime(2025, 3, 15, 12, 0, 0)
        return txn

    @patch("ofxparse.OfxParser.parse")
    def test_ofx_with_transactions_and_balance(self, mock_parse):
        txn1 = self._make_mock_txn(-50.0, name="PURCHASE", dt=datetime(2025, 3, 10))
        txn2 = self._make_mock_txn(1000.0, name="DEPOSIT", dt=datetime(2025, 3, 15))
        mock_ofx = self._make_mock_ofx([txn1, txn2], balance=4500.0)
        mock_parse.return_value = mock_ofx

        rows, start, end = parse(b"fake ofx data", is_ofx=True)

        assert len(rows) == 2
        assert rows[0]["amount"] == -50.0
        assert rows[1]["amount"] == 1000.0
        assert end == 4500.0

    @patch("ofxparse.OfxParser.parse")
    def test_ofx_zero_amount_skipped(self, mock_parse):
        txn = self._make_mock_txn(0.0, name="ZERO TXN")
        mock_ofx = self._make_mock_ofx([txn], balance=1000.0)
        mock_parse.return_value = mock_ofx

        rows, _, end = parse(b"fake", is_ofx=True)

        assert len(rows) == 0
        assert end == 1000.0

    @patch("ofxparse.OfxParser.parse")
    def test_ofx_no_balance(self, mock_parse):
        txn = self._make_mock_txn(-25.0, name="PURCHASE")
        mock_ofx = self._make_mock_ofx([txn], balance=None)
        mock_parse.return_value = mock_ofx

        rows, start, end = parse(b"fake", is_ofx=True)

        assert len(rows) == 1
        assert end is None

    @patch("ofxparse.OfxParser.parse")
    def test_ofx_display_name_uses_name_or_memo(self, mock_parse):
        txn = self._make_mock_txn(-10.0, name="", memo="MEMO TEXT")
        mock_ofx = self._make_mock_ofx([txn])
        mock_parse.return_value = mock_ofx

        rows, _, _ = parse(b"fake", is_ofx=True)

        assert rows[0]["display_name"] == "MEMO TEXT"


class TestParseDispatch:
    def test_csv_dispatch(self):
        csv = (
            "Date,Description,Amount\n"
            "03/15/2025,PURCHASE,-50.00\n"
        )
        rows, start, end = parse(csv, is_ofx=False)
        assert len(rows) == 1

    @patch("ofxparse.OfxParser.parse")
    def test_ofx_dispatch(self, mock_parse):
        mock_txn = MagicMock()
        mock_txn.amount = -50.0
        mock_txn.name = "PURCHASE"
        mock_txn.memo = ""
        mock_txn.date = datetime(2025, 3, 15)

        mock_stmt = MagicMock()
        mock_stmt.transactions = [mock_txn]
        mock_stmt.balance = 1000.0

        mock_ofx = MagicMock()
        mock_ofx.account.statement = mock_stmt
        mock_parse.return_value = mock_ofx

        rows, start, end = parse(b"fake", is_ofx=True)

        assert len(rows) == 1
