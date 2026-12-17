"""Chase credit card PDF statement parser with exact reconciliation.

Reconciles: previous balance - payments/credits + purchases + cash advances
+ balance transfers + fees + interest = new balance, and the payments and
purchases sections against their summary figures.
"""
from __future__ import annotations

import io
import re
from datetime import date
from decimal import Decimal

_PERIOD = re.compile(r"Opening/Closing Date (\d{2})/(\d{2})/(\d{2}) - (\d{2})/(\d{2})/(\d{2})")
# Chase prints amounts under one dollar without the leading zero (".86").
_ROW = re.compile(r"^(\d{2}/\d{2}) (.+?) (-?)\$?([\d,]*\.\d\d)$")
_DATED = re.compile(r"^\d{2}/\d{2} ")
_AMT = r" (-?)[+]?\$([\d,]+\.\d\d)"
_SUMMARY = {
    "prev": re.compile(r"Previous Balance" + _AMT),
    "credits": re.compile(r"Payment, Credits" + _AMT),
    "purchases": re.compile(r"Purchases" + _AMT),
    "cash": re.compile(r"Cash Advances" + _AMT),
    "transfers": re.compile(r"B.?alance Transfers" + _AMT),
    "fees": re.compile(r"Fees Charged" + _AMT),
    "interest": re.compile(r"Interest Charged" + _AMT),
    "new": re.compile(r"(?<!\w)New Balance" + _AMT),
}
_SECTIONS = {
    "PAYMENTS AND OTHER CREDITS": "credit",
    "PURCHASE": "purchase",
    "FEES CHARGED": "fee",
    "INTEREST CHARGED": "interest",
    "CASH ADVANCES": "cash",
    "BALANCE TRANSFERS": "transfer",
}
# Some pages print each heading letter twice ("AACCCCOOUUNNTT").
_ACTIVITY = re.compile(r"^A{1,2}C{2,4}O{1,2}U{1,2}N{1,2}T{1,2} A{1,2}C{1,2}T{1,2}I{1,2}V{1,2}I{1,2}T{1,2}Y{1,2}\b")
_AFTER = re.compile(r"Totals Year-to-Date|^I{1,2}N{1,2}T{1,2}E{1,2}R{1,2}E{1,2}S{1,2}T{1,2} C{1,2}H{1,2}A{1,2}R{1,2}G{1,2}E{1,2}S{1,2}$")


def is_chase_card_pdf(text: str) -> bool:
    return re.search(r"chase\.com", text, re.I) is not None and "Opening/Closing Date" in text


def _money(text: str) -> Decimal:
    return Decimal(text.replace(",", ""))


def _summary(text: str) -> dict[str, Decimal]:
    out: dict[str, Decimal] = {}
    for key, rx in _SUMMARY.items():
        m = rx.search(text)
        if not m:
            raise ValueError(f"Chase PDF: summary field '{key}' not found.")
        out[key] = _money(m.group(2)) * (-1 if m.group(1) else 1)
    return out


def _full_date(mmdd: str, end: date) -> date:
    month, day = int(mmdd[:2]), int(mmdd[3:])
    d = date(end.year, month, day)
    return d if d <= end else date(end.year - 1, month, day)


def parse(raw_bytes: bytes):
    import pdfplumber

    with pdfplumber.open(io.BytesIO(raw_bytes)) as pdf:
        text = "\n".join((p.extract_text() or "") for p in pdf.pages)
    if not is_chase_card_pdf(text):
        raise ValueError("Not a Chase card statement PDF.")
    pm = _PERIOD.search(text)
    if not pm:
        raise ValueError("Chase PDF: statement period not found.")
    start = date(2000 + int(pm.group(3)), int(pm.group(1)), int(pm.group(2)))
    end = date(2000 + int(pm.group(6)), int(pm.group(4)), int(pm.group(5)))
    summary = _summary(text)
    if summary["cash"] or summary["transfers"]:
        raise ValueError("Chase PDF: cash advances and balance transfers are not supported.")

    rows: list[dict] = []
    totals = {"credit": Decimal(0), "purchase": Decimal(0), "fee": Decimal(0),
              "interest": Decimal(0), "cash": Decimal(0), "transfer": Decimal(0)}
    mode, section = "before", None  # before / activity / after / points
    for raw in text.splitlines():
        line = " ".join(raw.split())
        if _ACTIVITY.match(line):
            mode, section = "activity", None
            continue
        if line == "PURCHASES AND REDEMPTIONS":
            mode = "points"  # rewards table; dated lines here are not transactions
            continue
        if mode == "activity":
            if _AFTER.search(line):
                mode = "after"
                continue
            if line in _SECTIONS:
                section = _SECTIONS[line]
                continue
        if not _DATED.match(line) or mode in ("before", "points"):
            continue
        m = _ROW.match(line)
        if mode != "activity" or not m or section is None:
            raise ValueError("Chase PDF: could not parse a transaction line.")
        trans = _full_date(m.group(1), end)
        if not start <= trans <= end:
            raise ValueError("Chase PDF: a transaction falls outside the statement period.")
        shown = _money(m.group(4).replace(".", "0.", 1) if m.group(4).startswith(".") else m.group(4))
        shown *= -1 if m.group(3) else 1
        desc = " ".join(m.group(2).split())
        totals[section] += shown
        if shown == 0:
            continue
        rows.append({
            "date": trans,
            "raw_description": desc,
            "display_name": desc,
            "amount": float(-shown),  # Chase shows charges positive, payments negative
            "original_institution_category": None,
            "transaction_type": "payment" if shown < 0 else "charge",
        })

    interest_total = summary["interest"]
    if interest_total != totals["interest"]:
        if totals["interest"] != 0:
            raise ValueError("Chase PDF reconciliation failed: interest rows do not match summary.")
        rows.append({
            "date": end, "raw_description": "Interest Charged", "display_name": "Interest Charged",
            "amount": float(-interest_total), "original_institution_category": None,
            "transaction_type": "charge",
        })
        totals["interest"] = interest_total

    credits = abs(summary["credits"])
    checks = {"credit": -credits, "purchase": summary["purchases"], "fee": summary["fees"]}
    for name, expected in checks.items():
        if totals[name] != expected:
            raise ValueError(f"Chase PDF reconciliation failed in section '{name}'.")
    expected_new = (summary["prev"] - credits + summary["purchases"] + summary["fees"]
                    + summary["interest"])
    if expected_new != summary["new"]:
        raise ValueError("Chase PDF reconciliation failed: summary does not add up to new balance.")
    if not rows:
        raise ValueError("Chase PDF: no transactions found.")
    return rows, float(summary["prev"]), float(summary["new"])
