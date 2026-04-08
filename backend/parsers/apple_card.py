"""Apple Card CSV parser."""
from __future__ import annotations

import csv
import io
from datetime import datetime


def _clean(text: str) -> str:
    return " ".join(text.strip().split())


def parse(text: str):
    """
    Apple Card CSV:
      Transaction Date, Clearing Date, Description, Merchant, Category, Type, Amount (USD)
    Amount: positive = charge → negative; negative = credit → positive
    Type "Payment" rows are skipped (balance payments, not purchases).
    Uses Merchant for display_name, falls back to Description.
    """
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for row in reader:
        txn_type_raw = _clean(row.get("Type", "")).lower()

        # Skip balance payments
        if txn_type_raw == "payment":
            continue

        merchant = _clean(row.get("Merchant", ""))
        description = _clean(row.get("Description", ""))
        display = merchant if merchant else description

        amount_str = (row.get("Amount (USD)") or "").strip()
        if not amount_str:
            continue
        raw_amount = float(amount_str)
        if raw_amount == 0:
            continue

        # positive = charge → flip; negative = credit → flip
        amount = -raw_amount

        date_str = (row.get("Transaction Date") or "").strip()
        dt = datetime.strptime(date_str, "%m/%d/%Y").date()

        inst_category = _clean(row.get("Category", ""))

        if amount > 0:
            txn_type = "refund"
        else:
            txn_type = "charge"

        rows.append({
            "date": dt,
            "raw_description": description,
            "display_name": display,
            "amount": amount,
            "original_institution_category": inst_category or None,
            "transaction_type": txn_type,
        })

    return rows, None, None
