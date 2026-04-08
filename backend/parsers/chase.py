"""Chase Prime Visa CSV parser."""
from __future__ import annotations

import csv
import io
from datetime import datetime


def _clean(text: str) -> str:
    return " ".join(text.strip().split())


def parse(text: str):
    """
    Returns (rows, starting_balance, ending_balance).
    Chase CSV: Transaction Date, Post Date, Description, Category, Type, Amount
    Amount: negative = charge, positive = payment/credit
    """
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for row in reader:
        raw_desc = _clean(row.get("Description", ""))
        amount_str = (row.get("Amount") or "").strip()
        if not amount_str:
            continue
        amount = float(amount_str)
        if amount == 0:
            continue

        date_str = (row.get("Transaction Date") or "").strip()
        dt = datetime.strptime(date_str, "%m/%d/%Y").date()

        inst_category = _clean(row.get("Category", ""))
        txn_type_raw = _clean(row.get("Type", "")).lower()

        # Determine transaction type
        if amount > 0:
            txn_type = "payment" if "payment" in txn_type_raw else "refund"
        else:
            txn_type = "charge"

        rows.append({
            "date": dt,
            "raw_description": raw_desc,
            "display_name": raw_desc,
            "amount": amount,  # already correct sign convention
            "original_institution_category": inst_category or None,
            "transaction_type": txn_type,
        })

    return rows, None, None
