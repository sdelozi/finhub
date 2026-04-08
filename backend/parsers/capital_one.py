"""Capital One (Savor Card) CSV parser."""
from __future__ import annotations

import csv
import io
from datetime import datetime


def _clean(text: str) -> str:
    return " ".join(text.strip().split())


def parse(text: str):
    """
    Capital One CSV:
      Transaction Date, Posted Date, Card No., Description, Category, Debit, Credit
    Debit = charge (→ negative), Credit = payment (→ positive).
    Date format: YYYY-MM-DD
    """
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for row in reader:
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

        date_str = (row.get("Transaction Date") or "").strip()
        dt = datetime.strptime(date_str, "%Y-%m-%d").date()

        inst_category = _clean(row.get("Category", ""))

        rows.append({
            "date": dt,
            "raw_description": raw_desc,
            "display_name": raw_desc,
            "amount": amount,
            "original_institution_category": inst_category or None,
            "transaction_type": txn_type,
        })

    return rows, None, None
