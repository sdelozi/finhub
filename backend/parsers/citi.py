"""Citi CSV parser."""
from __future__ import annotations

import csv
import io
from datetime import datetime


def _clean(text: str) -> str:
    return " ".join(text.strip().split())


def _find_header_line(text: str) -> str:
    """Citi may prepend summary rows before the real CSV header. Skip until we find it."""
    lines = text.splitlines()
    start_idx = 0
    for i, line in enumerate(lines):
        if "Status" in line and "Date" in line and "Description" in line:
            start_idx = i
            break
    return "\n".join(lines[start_idx:])


def parse(text: str):
    """
    Citi CSV:
      Status, Date, Description, Debit, Credit
    Debit = charge (→ negative), Credit = payment (→ positive).
    Date format: MM/DD/YYYY
    """
    cleaned = _find_header_line(text)
    reader = csv.DictReader(io.StringIO(cleaned))
    rows = []
    for row in reader:
        status = _clean(row.get("Status", "")).lower()
        if status and status != "cleared":
            # Skip pending or other non-final statuses
            pass  # still include — some exports only show cleared

        raw_desc = _clean(row.get("Description", ""))
        debit_str = (row.get("Debit") or "").strip()
        credit_str = (row.get("Credit") or "").strip()

        if debit_str:
            amount = -abs(float(debit_str))
            txn_type = "charge"
        elif credit_str:
            amount = abs(float(credit_str))
            txn_type = "payment"
        else:
            continue

        if amount == 0:
            continue

        date_str = (row.get("Date") or "").strip()
        dt = datetime.strptime(date_str, "%m/%d/%Y").date()

        rows.append({
            "date": dt,
            "raw_description": raw_desc,
            "display_name": raw_desc,
            "amount": amount,
            "original_institution_category": None,
            "transaction_type": txn_type,
        })

    return rows, None, None
