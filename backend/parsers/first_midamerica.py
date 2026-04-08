"""1st MidAmerica Credit Union — CSV and OFX/QFX parser."""
from __future__ import annotations

import csv
import io
from datetime import datetime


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


def parse(text_or_bytes, *, is_ofx: bool = False):
    if is_ofx:
        return _parse_ofx(text_or_bytes)
    return _parse_csv(text_or_bytes)
