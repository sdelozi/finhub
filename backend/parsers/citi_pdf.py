"""Citi credit card PDF statement parser with exact reconciliation.

Reconciles: previous balance - payments - credits + purchases + cash advances
+ fees + interest = new balance, and each transaction section against its
summary figure.
"""
from __future__ import annotations

import io
import re
from datetime import date
from decimal import Decimal

_PERIOD = re.compile(r"Billing Period: (\d{2})/(\d{2})/(\d{2})-(\d{2})/(\d{2})/(\d{2})")
_ROW = re.compile(r"^(\d{2}/\d{2})(?: (\d{2}/\d{2}))? (.+?) (-?)\$([\d,]+\.\d\d)$")
_DATED = re.compile(r"^\d{2}/\d{2} ")
_AMT = r"(-?)[+]?\$([\d,]+\.\d\d)"
_SUMMARY = {
    "prev": re.compile(r"Previous balance \$([\d,]+\.\d\d)"),
    "payments": re.compile(r"\bPayments " + _AMT),
    "credits": re.compile(r"\bCredits " + _AMT),
    "purchases": re.compile(r"\bPurchases " + _AMT),
    "cash": re.compile(r"Cash advances " + _AMT),
    "fees": re.compile(r"\bFees " + _AMT),
    "interest": re.compile(r"\bInterest " + _AMT),
    "new": re.compile(r"(?<!\w)New balance \$(-?[\d,]+\.\d\d)"),
}
_INTEREST_TOTAL = re.compile(r"Total interest charged in this billing period \$([\d,]+\.\d\d)")
_SECTIONS = (
    ("Payments, Credits and Adjustments", "credit"),
    ("Standard Purchases", "purchase"),
    ("Fees Charged", "fee"),
    ("Interest Charged", "interest"),
    ("Cash Advances", "cash"),
)


def is_citi_card_pdf(text: str) -> bool:
    return re.search(r"www\.citi(cards)?\.com", text) is not None and "Billing Period:" in text


def _money(text: str) -> Decimal:
    return Decimal(text.replace(",", ""))


def _summary(text: str) -> dict[str, Decimal]:
    start = text.find("Account Summary")
    if start < 0:
        raise ValueError("Citi PDF: account summary not found.")
    scope = text[start:]
    out: dict[str, Decimal] = {}
    for key, rx in _SUMMARY.items():
        m = rx.search(scope)
        if not m:
            raise ValueError(f"Citi PDF: summary field '{key}' not found.")
        out[key] = _money(m.group(m.lastindex))
    return out


def _full_date(mmdd: str, end: date) -> date:
    month, day = int(mmdd[:2]), int(mmdd[3:])
    d = date(end.year, month, day)
    return d if d <= end else date(end.year - 1, month, day)

def parse(raw_bytes: bytes):
    import pdfplumber

    with pdfplumber.open(io.BytesIO(raw_bytes)) as pdf:
        text = "\n".join((p.extract_text() or "") for p in pdf.pages)
    if not is_citi_card_pdf(text):
        raise ValueError("Not a Citi card statement PDF.")
    pm = _PERIOD.search(text)
    if not pm:
        raise ValueError("Citi PDF: billing period not found.")
    start = date(2000 + int(pm.group(3)), int(pm.group(1)), int(pm.group(2)))
    end = date(2000 + int(pm.group(6)), int(pm.group(4)), int(pm.group(5)))
    summary = _summary(text)

    # Dated rows are assigned to the section header that precedes them.
    body = text[text.find("Account Summary"):]
    rows: list[dict] = []
    totals = {"credit": Decimal(0), "purchase": Decimal(0), "fee": Decimal(0),
              "interest": Decimal(0), "cash": Decimal(0)}
    section = None
    for raw in body.splitlines():
        line = raw.strip()
        for label, name in _SECTIONS:
            if line.startswith(label):
                section = name
                break
        else:
            if not _DATED.match(line):
                continue
            m = _ROW.match(line)
            if not m or section is None:
                raise ValueError("Citi PDF: could not parse a transaction line.")
            trans = _full_date(m.group(1), end)
            posted = _full_date(m.group(2) or m.group(1), end)
            if not start <= posted <= end:
                raise ValueError("Citi PDF: a transaction falls outside the billing period.")
            shown = _money(m.group(5)) * (-1 if m.group(4) else 1)
            desc = " ".join(m.group(3).split())
            totals[section] += shown
            if shown == 0:
                continue  # e.g. a $0.00 annual fee line
            rows.append({
                "date": trans,
                "raw_description": desc,
                "display_name": desc,
                "amount": float(-shown),  # Citi shows charges positive, payments negative
                "original_institution_category": None,
                "transaction_type": "payment" if shown < 0 else "charge",
            })

    # Interest appears only as a period total when there is no dated row.
    interest_total = summary["interest"]
    if interest_total != totals["interest"]:
        if totals["interest"] != 0:
            raise ValueError("Citi PDF reconciliation failed: interest rows do not match summary.")
        rows.append({
            "date": end, "raw_description": "Interest Charged", "display_name": "Interest Charged",
            "amount": float(-interest_total), "original_institution_category": None,
            "transaction_type": "charge",
        })
        totals["interest"] = interest_total

    checks = {
        "credit": -(summary["payments"] + summary["credits"]),
        "purchase": summary["purchases"],
        "fee": summary["fees"],
        "cash": summary["cash"],
    }
    for name, expected in checks.items():
        if totals[name] != expected:
            raise ValueError(f"Citi PDF reconciliation failed in section '{name}'.")
    expected_new = (summary["prev"] - summary["payments"] - summary["credits"]
                    + summary["purchases"] + summary["cash"] + summary["fees"] + summary["interest"])
    if expected_new != summary["new"]:
        raise ValueError("Citi PDF reconciliation failed: summary does not add up to new balance.")
    if not rows:
        raise ValueError("Citi PDF: no transactions found.")
    return rows, float(summary["prev"]), float(summary["new"])
