"""1st MidAmerica Credit Union — CSV, OFX/QFX, and PDF parser."""
from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal

from parsers.midamerica_pdf_sections import select_checking_table
from parsers.midamerica_reconciliation import (
    ReconciliationRow,
    reconcile,
    reconcile_running_balances,
)


def _clean(text: str) -> str:
    return " ".join(text.strip().split())


def _parse_csv(text: str):
    """
    CSV columns: Date, Description, Amount, Balance (optional running balance)
    Amount: positive = deposit, negative = withdrawal
    Date format: MM/DD/YYYY
    """
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    first_balance: float | None = None
    last_balance: float | None = None

    for row in reader:
        raw_desc = _clean(row.get("Description", ""))
        amount_str = (row.get("Amount") or "").strip()
        if not amount_str:
            continue
        amount = float(amount_str)
        if amount == 0:
            continue

        date_str = (row.get("Date") or "").strip()
        dt = datetime.strptime(date_str, "%m/%d/%Y").date()

        bal_str = (row.get("Balance") or "").strip()
        if bal_str:
            bal = float(bal_str)
            if first_balance is None:
                first_balance = bal
            last_balance = bal

        if amount > 0:
            txn_type = "deposit"
        else:
            txn_type = "charge"

        rows.append({
            "date": dt,
            "raw_description": raw_desc,
            "display_name": raw_desc,
            "amount": amount,
            "original_institution_category": None,
            "transaction_type": txn_type,
        })

    # First balance = starting (before transactions), last = ending
    return rows, first_balance, last_balance


def _parse_ofx(raw_bytes: bytes):
    """Parse OFX/QFX using ofxparse."""
    try:
        from ofxparse import OfxParser
    except ImportError:
        raise ImportError("ofxparse is required to parse OFX/QFX files. Install with: pip install ofxparse")

    ofx = OfxParser.parse(io.BytesIO(raw_bytes))
    rows = []
    ending_balance: float | None = None

    if ofx.account and ofx.account.statement:
        stmt = ofx.account.statement
        if hasattr(stmt, "balance") and stmt.balance is not None:
            ending_balance = float(stmt.balance)

        for txn in stmt.transactions:
            amount = float(txn.amount)
            if amount == 0:
                continue

            dt = txn.date.date() if hasattr(txn.date, "date") else txn.date
            name = getattr(txn, "name", "") or ""
            memo = getattr(txn, "memo", "") or ""
            raw_desc = _clean(f"{name} {memo}".strip())

            if amount > 0:
                txn_type = "deposit"
            else:
                txn_type = "charge"

            rows.append({
                "date": dt,
                "raw_description": raw_desc,
                "display_name": _clean(name) if name else raw_desc,
                "amount": amount,
                "original_institution_category": None,
                "transaction_type": txn_type,
            })

    return rows, None, ending_balance


_TXN_RE = re.compile(
    r"^(\d{2}/\d{2})\s+(Deposit|Withdrawal|Dividend)\s+(.+?)\s+"
    r"(\$?[\d,]+\.[\d]+)-?\s+(\$?[\d,]+\.[\d]+)-?$"
)
_DATED_LINE_RE = re.compile(r"^\d{1,2}/\d{1,2}(?:/\d{2,4})?\s+\S")
_TXN_HEADER = "Date Transaction Description Amount- Balance-"


def _parse_amount(raw: str) -> Decimal:
    if not re.fullmatch(r"\$?(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}", raw):
        raise ValueError("Invalid transaction amount in PDF.")
    return Decimal(raw.replace("$", "").replace(",", ""))


def _transaction_date(raw: str, start: date, end: date, page_number: int) -> date:
    month, day = map(int, raw.split("/"))
    candidates = []
    for year in range(start.year, end.year + 1):
        try:
            candidate = date(year, month, day)
        except ValueError:
            continue
        if start <= candidate <= end:
            candidates.append(candidate)
            if len(candidates) > 1:
                break
    if len(candidates) != 1:
        raise ValueError(
            f"Invalid, out-of-period, or ambiguous transaction date on PDF page {page_number}."
        )
    return candidates[0]


def _parse_pdf(raw_bytes: bytes):
    """Parse a digitally generated PDF statement from 1st MidAmerica CU."""
    import pdfplumber

    with pdfplumber.open(io.BytesIO(raw_bytes)) as pdf:
        page_texts = []
        blank_pages = []
        for page_number, page in enumerate(pdf.pages, start=1):
            text = page.extract_text()
            if not text or not text.strip():
                blank_pages.append(page_number)
                continue
            if blank_pages:
                raise ValueError(
                    f"Could not extract text from PDF page {blank_pages[0]}; "
                    "image-only or empty pages before statement content are not supported."
                )
            page_texts.append(text)
        if not page_texts:
            raise ValueError("Could not extract text from PDF; image-only PDFs are not supported.")
    full_text = "\n".join(page_texts)

    period_match = re.search(
        r"Statement For:\s*(\d{2}/\d{2}/\d{4})\s*-\s*(\d{2}/\d{2}/\d{4})",
        full_text,
    )
    if not period_match:
        raise ValueError(
            "Could not determine statement year or statement period from PDF. "
            "Expected 'Statement For: ...' header."
        )
    try:
        period_start = datetime.strptime(period_match.group(1), "%m/%d/%Y").date()
        period_end = datetime.strptime(period_match.group(2), "%m/%d/%Y").date()
    except ValueError:
        raise ValueError("Invalid statement period in PDF.") from None
    if period_start > period_end:
        raise ValueError("Invalid statement period in PDF.")

    table = select_checking_table(page_texts)
    rows = []
    reconciliation_rows = []
    running_balances = []
    in_txn_section = False
    heading_lines = dict(table.heading_lines)
    for page_number, text in enumerate(page_texts, start=1):
        page_heading = heading_lines.get(page_number - 1)
        for line_number, line in enumerate(text.splitlines()):
            if _TXN_HEADER in line:
                if heading_lines.get(page_number - 1) == line_number:
                    in_txn_section = True
                continue
            if not in_txn_section:
                continue
            line = line.strip()
            if not line:
                continue
            if _DATED_LINE_RE.match(line) and (
                page_heading is None or line_number < page_heading
            ):
                raise ValueError(
                    f"Unassociated transaction-like row on PDF page {page_number}."
                )
            m = _TXN_RE.match(line)
            if not m:
                if _DATED_LINE_RE.match(line):
                    raise ValueError(
                        f"Unrecognized transaction-like row on PDF page {page_number}; "
                        "the statement layout may not be supported."
                    )
                continue

            date_str, txn_type_raw, description, amount_raw, _balance_raw = (
                m.group(1), m.group(2), m.group(3).strip(), m.group(4), m.group(5),
            )

            dt = _transaction_date(date_str, period_start, period_end, page_number)
            exact_amount = _parse_amount(amount_raw)
            parsed_balance = _parse_amount(_balance_raw)
            reconciliation_row = ReconciliationRow(txn_type_raw, exact_amount)
            reconciliation_rows.append(reconciliation_row)
            running_balances.append((reconciliation_row, parsed_balance))
            amount = float(exact_amount)

            if txn_type_raw in ("Deposit", "Dividend"):
                transaction_type = "deposit"
            else:
                amount = -amount
                transaction_type = "charge"

            rows.append({
                "date": dt,
                "raw_description": description,
                "display_name": description,
                "amount": amount,
                "original_institution_category": None,
                "transaction_type": transaction_type,
            })

    if not in_txn_section:
        raise ValueError(
            "Could not find a supported transaction table heading in PDF; "
            "the statement layout may not be supported."
        )

    reconcile(table.summary, reconciliation_rows)
    reconcile_running_balances(table.summary.opening, running_balances)
    return rows, float(table.summary.opening), float(table.summary.closing)


def parse(text_or_bytes, *, is_ofx: bool = False, is_pdf: bool = False):
    if is_pdf:
        return _parse_pdf(text_or_bytes)
    if is_ofx:
        return _parse_ofx(text_or_bytes)
    return _parse_csv(text_or_bytes)
