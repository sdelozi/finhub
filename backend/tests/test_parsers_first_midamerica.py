"""Tests for 1st MidAmerica Credit Union CSV/OFX/PDF parser."""
import pytest
import re
from unittest.mock import patch, MagicMock
from datetime import datetime, date
from decimal import Decimal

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


# ---------------------------------------------------------------------------
# PDF test fixtures
# ---------------------------------------------------------------------------

_STATEMENT_HEADER = (
    "Statement For: 01/01/2026 - 01/31/2026\n"
)

_SUMMARY_BLOCK = (
    "Beginning Balance $5.00-\n"
    "Ending Balance $5.00-\n"
    "Beginning Balance $3,200.00-\n"
    "4 Total Deposits for 6,000.00-\n"
    "3 Total Withdrawals for 2,800.00-\n"
    "Ending Balance $6,400.00-\n"
)

_TXN_HEADER = "Date Transaction Description Amount- Balance-\n"


def _make_pdf_mock(page_texts: list[str]) -> MagicMock:
    """Make consistent summaries for legacy transaction-format tests."""
    matches = [
        match
        for text in page_texts
        for match in re.finditer(
            r"^\d{2}/\d{2} (Deposit|Withdrawal|Dividend) .+? "
            r"\$?([\d,]+\.\d+)-? \$?[\d,]+\.\d+-?$",
            text,
            re.MULTILINE,
        )
    ]
    deposits = [Decimal(m.group(2).replace(",", "")) for m in matches
                if m.group(1) in ("Deposit", "Dividend")]
    withdrawals = [Decimal(m.group(2).replace(",", "")) for m in matches
                   if m.group(1) == "Withdrawal"]
    deposited = sum(deposits, Decimal(0))
    withdrawn = sum(withdrawals, Decimal(0))
    summary = (
        "Primary Share Beginning Balance $5.00-\n"
        "Ending Balance $5.00-\n"
        "Interest Checking Beginning Balance $3,200.00-\n"
        f"{len(deposits)} Total Deposits for ${deposited:.2f}-\n"
        f"{len(withdrawals)} Total Withdrawals for ${withdrawn:.2f}-\n"
        f"Ending Balance ${Decimal('3200.00') + deposited - withdrawn:.2f}-\n"
        "Interest Checking Transaction Detail\n"
    )
    page_texts = [text.replace(_SUMMARY_BLOCK, summary) for text in page_texts]
    running = Decimal("3200.00")
    transaction = re.compile(
        r"^(\d{2}/\d{2} (Deposit|Withdrawal|Dividend) .+? "
        r"\$?([\d,]+\.\d+)-? )(\$?[\d,]+\.\d+)(-?)$",
        re.MULTILINE,
    )

    def update_balance(match):
        nonlocal running
        amount = Decimal(match.group(3).replace(",", ""))
        running += -amount if match.group(2) == "Withdrawal" else amount
        return f"{match.group(1)}{running:.2f}{match.group(5)}"

    page_texts = [transaction.sub(update_balance, text) for text in page_texts]
    for index in range(1, len(page_texts)):
        if _TXN_HEADER in page_texts[index]:
            page_texts[index] = page_texts[index].replace(
                _TXN_HEADER, "Interest Checking Continued\n" + _TXN_HEADER
            )
    mock_pdf = MagicMock()
    mock_pages = []
    for text in page_texts:
        page = MagicMock()
        page.extract_text.return_value = text
        mock_pages.append(page)
    mock_pdf.pages = mock_pages
    mock_pdf.__enter__ = lambda s: s
    mock_pdf.__exit__ = MagicMock(return_value=False)
    return mock_pdf


class TestFirstMidamericaPdfHappyPath:

    def test_single_deposit_parsed_correctly(self):
        page = (
            _STATEMENT_HEADER + _SUMMARY_BLOCK + _TXN_HEADER
            + "01/10 Deposit ACH Payroll Credit Smith,John $2,450.00- $5,650.00-\n"
        )
        with patch("pdfplumber.open", return_value=_make_pdf_mock([page])):
            rows, start, end = parse(b"fake pdf bytes", is_pdf=True)
        assert len(rows) == 1
        assert rows[0]["amount"] == 2450.00
        assert rows[0]["transaction_type"] == "deposit"
        assert rows[0]["date"] == date(2026, 1, 10)
        assert rows[0]["raw_description"] == "ACH Payroll Credit Smith,John"

    def test_single_withdrawal_parsed_correctly(self):
        page = (
            _STATEMENT_HEADER + _SUMMARY_BLOCK + _TXN_HEADER
            + "01/15 Withdrawal ACH Electric Bill Payment 125.75- 5,524.25-\n"
        )
        with patch("pdfplumber.open", return_value=_make_pdf_mock([page])):
            rows, _, _ = parse(b"fake", is_pdf=True)
        assert rows[0]["amount"] == -125.75
        assert rows[0]["transaction_type"] == "charge"

    def test_dividend_parsed_as_positive_deposit(self):
        page = (
            _STATEMENT_HEADER + _SUMMARY_BLOCK + _TXN_HEADER
            + "01/31 Dividend Deposit 0.05- 3,200.05\n"
        )
        with patch("pdfplumber.open", return_value=_make_pdf_mock([page])):
            rows, _, _ = parse(b"fake", is_pdf=True)
        assert rows[0]["amount"] == 0.05
        assert rows[0]["transaction_type"] == "deposit"

    def test_starting_and_ending_balance_from_checking_summary(self):
        page = _STATEMENT_HEADER + _SUMMARY_BLOCK + _TXN_HEADER
        with patch("pdfplumber.open", return_value=_make_pdf_mock([page])):
            rows, start, end = parse(b"fake", is_pdf=True)
        assert start == 3200.00
        assert end == 3200.00

    def test_multi_page_pdf_all_transactions_returned(self):
        page1 = (
            _STATEMENT_HEADER + _SUMMARY_BLOCK + _TXN_HEADER
            + "01/10 Deposit ACH Payroll $2,450.00- $5,650.00-\n"
            + "01/11 Withdrawal ACH Rent 1,200.00- 4,450.00-\n"
        )
        page2 = (
            _TXN_HEADER
            + "01/20 Withdrawal ACH Car Payment 300.00- 4,150.00-\n"
            + "01/25 Deposit ACH Refund 50.00- 4,200.00-\n"
        )
        with patch("pdfplumber.open", return_value=_make_pdf_mock([page1, page2])):
            rows, _, _ = parse(b"fake", is_pdf=True)
        assert len(rows) == 4

    def test_amount_with_dollar_sign_prefix(self):
        page = (
            _STATEMENT_HEADER + _SUMMARY_BLOCK + _TXN_HEADER
            + "01/25 Deposit ACH Direct Deposit $3,100.00- $6,300.00-\n"
        )
        with patch("pdfplumber.open", return_value=_make_pdf_mock([page])):
            rows, _, _ = parse(b"fake", is_pdf=True)
        assert rows[0]["amount"] == 3100.00

    def test_amount_with_commas_parsed_correctly(self):
        page = (
            _STATEMENT_HEADER + _SUMMARY_BLOCK + _TXN_HEADER
            + "01/20 Withdrawal ACH Car Payment 1,275.50- 4,248.75-\n"
        )
        with patch("pdfplumber.open", return_value=_make_pdf_mock([page])):
            rows, _, _ = parse(b"fake", is_pdf=True)
        assert rows[0]["amount"] == -1275.50

    def test_description_with_comma_preserved(self):
        page = (
            _STATEMENT_HEADER + _SUMMARY_BLOCK + _TXN_HEADER
            + "01/10 Deposit ACH Payroll Credit Smith,John $2,450.00- $5,650.00-\n"
        )
        with patch("pdfplumber.open", return_value=_make_pdf_mock([page])):
            rows, _, _ = parse(b"fake", is_pdf=True)
        assert "Smith,John" in rows[0]["raw_description"]

    def test_display_name_equals_raw_description(self):
        page = (
            _STATEMENT_HEADER + _SUMMARY_BLOCK + _TXN_HEADER
            + "01/10 Deposit ACH Payroll $1,000.00- $4,200.00-\n"
        )
        with patch("pdfplumber.open", return_value=_make_pdf_mock([page])):
            rows, _, _ = parse(b"fake", is_pdf=True)
        assert rows[0]["display_name"] == rows[0]["raw_description"]

    def test_original_institution_category_is_none(self):
        page = (
            _STATEMENT_HEADER + _SUMMARY_BLOCK + _TXN_HEADER
            + "01/10 Deposit ACH Payroll $1,000.00- $4,200.00-\n"
        )
        with patch("pdfplumber.open", return_value=_make_pdf_mock([page])):
            rows, _, _ = parse(b"fake", is_pdf=True)
        assert rows[0]["original_institution_category"] is None

    def test_all_three_transaction_types_in_one_statement(self):
        page = (
            _STATEMENT_HEADER + _SUMMARY_BLOCK + _TXN_HEADER
            + "01/10 Deposit ACH Payroll $2,450.00- $5,650.00-\n"
            + "01/15 Withdrawal ACH Electric Bill 125.75- 5,524.25-\n"
            + "01/31 Dividend Deposit 0.05- 5,524.30\n"
        )
        with patch("pdfplumber.open", return_value=_make_pdf_mock([page])):
            rows, _, _ = parse(b"fake", is_pdf=True)
        assert len(rows) == 3
        types = {r["transaction_type"] for r in rows}
        assert types == {"deposit", "charge"}


class TestFirstMidamericaPdfEdgeCases:

    def test_non_transaction_lines_are_skipped(self):
        page = (
            _STATEMENT_HEADER + _SUMMARY_BLOCK + _TXN_HEADER
            + "This is a garbage line that should be skipped\n"
            + "01/10 Deposit ACH Payroll $2,450.00- $5,650.00-\n"
            + "Another garbage line\n"
            + "01/15 Withdrawal ACH Electric Bill 125.75- 5,524.25-\n"
        )
        with patch("pdfplumber.open", return_value=_make_pdf_mock([page])):
            rows, _, _ = parse(b"fake", is_pdf=True)
        assert len(rows) == 2

    def test_missing_statement_for_header_raises_value_error(self):
        page = (
            "Some random header\n"
            + _SUMMARY_BLOCK + _TXN_HEADER
            + "01/10 Deposit ACH Payroll $1,000.00- $4,200.00-\n"
        )
        with patch("pdfplumber.open", return_value=_make_pdf_mock([page])):
            with pytest.raises(ValueError, match="(?i)statement year"):
                parse(b"fake", is_pdf=True)

    def test_zero_amount_transaction_is_rejected(self):
        page = (
            _STATEMENT_HEADER + _SUMMARY_BLOCK + _TXN_HEADER
            + "01/10 Deposit ACH Zero Test 0.00- 5,000.00-\n"
        )
        with patch("pdfplumber.open", return_value=_make_pdf_mock([page])):
            with pytest.raises(ValueError, match="transaction amount"):
                parse(b"fake", is_pdf=True)

    def test_missing_checking_summary_is_rejected(self):
        page = (
            _STATEMENT_HEADER
            + _TXN_HEADER
            + "01/10 Deposit ACH Payroll $1,000.00- $4,200.00-\n"
        )
        with patch("pdfplumber.open", return_value=_make_pdf_mock([page])):
            with pytest.raises(ValueError, match="summary"):
                parse(b"fake", is_pdf=True)

    def test_pdf_with_no_transactions_returns_empty_list(self):
        page = _STATEMENT_HEADER + _SUMMARY_BLOCK + _TXN_HEADER
        with patch("pdfplumber.open", return_value=_make_pdf_mock([page])):
            rows, start, end = parse(b"fake", is_pdf=True)
        assert rows == []
        assert start == 3200.00
        assert end == 3200.00

    def test_trailing_dash_optional_on_last_row(self):
        page = (
            _STATEMENT_HEADER + _SUMMARY_BLOCK + _TXN_HEADER
            + "01/31 Dividend Deposit 0.05- 3,200.05\n"
        )
        with patch("pdfplumber.open", return_value=_make_pdf_mock([page])):
            rows, _, _ = parse(b"fake", is_pdf=True)
        assert len(rows) == 1
        assert rows[0]["amount"] == 0.05

    def test_amount_without_dollar_sign_and_without_trailing_dash(self):
        page = (
            _STATEMENT_HEADER + _SUMMARY_BLOCK + _TXN_HEADER
            + "01/15 Withdrawal ACH Broadband Svc 42.00- 5,582.25-\n"
        )
        with patch("pdfplumber.open", return_value=_make_pdf_mock([page])):
            rows, _, _ = parse(b"fake", is_pdf=True)
        assert rows[0]["amount"] == -42.00

    def test_is_pdf_false_does_not_call_pdfplumber(self):
        csv = (
            "Date,Description,Amount\n"
            "03/15/2025,PURCHASE,-50.00\n"
        )
        with patch("pdfplumber.open") as mock_open:
            rows, _, _ = parse(csv, is_pdf=False)
        mock_open.assert_not_called()
        assert len(rows) == 1
