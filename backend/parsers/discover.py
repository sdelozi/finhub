"""Discover CSV parser."""
from __future__ import annotations

import csv
import io
from datetime import datetime


def _clean(text: str) -> str:
    return " ".join(text.strip().split())


def parse(text: str):
    """
    Discover CSV: Trans. Date, Post Date, Description, Amount, Category
    Amount: positive = charge (FLIP sign), negative = credit/payment (FLIP sign)
    Normalised: negative = spending, positive = income
    """
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for row in reader:
        raw_desc = _clean(row.get("Description", ""))
        amount_str = (row.get("Amount") or "").strip()
        if not amount_str:
            continue
        raw_amount = float(amount_str)
        if raw_amount == 0:
            continue

        # Discover: positive = charge → flip to negative; negative = credit → flip to positive
        amount = -raw_amount

        date_str = (row.get("Trans. Date") or "").strip()
        dt = datetime.strptime(date_str, "%m/%d/%Y").date()

        inst_category = _clean(row.get("Category", ""))

        txn_type = "payment" if amount > 0 else "charge"

        rows.append({
            "date": dt,
            "raw_description": raw_desc,
            "display_name": raw_desc,
            "amount": amount,
            "original_institution_category": inst_category or None,
            "transaction_type": txn_type,
        })

    return rows, None, None
