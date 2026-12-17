"""Apple Card PDF statement parser with exact reconciliation."""
from __future__ import annotations

import io
import re
from datetime import date, datetime
from decimal import Decimal

_ROW = re.compile(
    r"^(\d{2}/\d{2}/\d{4}) (.+?)(?: -?\d+% \$[\d,]+\.\d\d)? (-?)\$([\d,]+\.\d\d)$"
)
_ADJ = re.compile(r"^Daily Cash Adjustment -?\d+% (-?)\$([\d,]+\.\d\d)$")
_MONEY = r"(-?)\$([\d,]+\.\d\d)"
_PREV = re.compile(r"^Previous Total Balance " + _MONEY + "$")
_NEW = re.compile(r"^Total Balance " + _MONEY + "$")
_TOTAL_PAYMENTS = re.compile(r"^Total payments for this period " + _MONEY + "$")
_TOTAL_CHARGES = re.compile(r"^Total charges, credits and returns " + _MONEY + "$")
_TOTAL_INTEREST = re.compile(r"^Total interest for this month " + _MONEY + "$")


def is_apple_card_pdf(text: str) -> bool:
    return "Apple Card Customer" in text and "Goldman Sachs Bank" in text


def _dec(m: re.Match, sign_group: int = 1) -> Decimal:
    value = Decimal(m.group(sign_group + 1).replace(",", ""))
    return -value if m.group(sign_group) else value


def parse(raw_bytes: bytes):
    import pdfplumber

    with pdfplumber.open(io.BytesIO(raw_bytes)) as pdf:
        text = "\n".join((p.extract_text() or "") for p in pdf.pages)
    if not is_apple_card_pdf(text):
        raise ValueError("Not an Apple Card statement PDF.")
    lines = [ln.strip() for ln in text.splitlines()]

    prev = new = pay_total = chg_total = interest = None
    rows: list[dict] = []
    section = None
    for line in lines:
        for pat, name in ((_PREV, "prev"), (_NEW, "new"), (_TOTAL_PAYMENTS, "pay"),
                          (_TOTAL_CHARGES, "chg"), (_TOTAL_INTEREST, "int")):
            m = pat.match(line)
            if m:
                value = _dec(m)
                if name == "prev" and prev is None:
                    prev = value
                elif name == "new" and new is None:
                    new = value
                elif name == "pay":
                    pay_total = value
                elif name == "chg":
                    chg_total = value
                elif name == "int":
                    interest = value
        if line == "Payments":
            section = "payments"
            continue
        if line == "Transactions":
            section = "transactions"
            continue
        if line in ("Daily Cash", "Interest Charged") or line.startswith("Total Daily Cash"):
            section = None
            continue
        if section is None:
            continue
        am = _ADJ.match(line)
        if am and section == "transactions" and rows:
            # Clawback of Daily Cash earned on a returned purchase; it counts as a charge.
            adj = Decimal(am.group(2).replace(",", ""))
            adj = -adj if am.group(1) else adj
            rows.append({
                "date": rows[-1]["date"],
                "raw_description": "Daily Cash Adjustment",
                "display_name": "Daily Cash Adjustment",
                "amount": float(-adj),
                "original_institution_category": None,
                "transaction_type": "charge" if adj > 0 else "payment",
                "_section": section,
            })
            continue
        rm = _ROW.match(line)
        if not rm:
            continue
        amount = Decimal(rm.group(4).replace(",", ""))
        if rm.group(3):
            amount = -amount
        # Statement shows charges positive and payments/returns negative; we flip it.
        signed = -amount
        desc = " ".join(rm.group(2).split())
        rows.append({
            "date": datetime.strptime(rm.group(1), "%m/%d/%Y").date(),
            "raw_description": desc,
            "display_name": desc,
            "amount": float(signed),
            "original_institution_category": None,
            "transaction_type": "payment" if section == "payments" else
                                ("charge" if signed < 0 else "payment"),
            "_section": section,
        })

    missing = [n for n, v in (("previous balance", prev), ("total balance", new),
                              ("total payments", pay_total), ("total charges", chg_total),
                              ("total interest", interest)) if v is None]
    if missing:
        raise ValueError("Apple Card PDF: statement summary is missing " + ", ".join(missing) + ".")

    pay_rows = sum((-Decimal(str(r["amount"])) for r in rows if r["_section"] == "payments"), Decimal(0))
    chg_rows = sum((-Decimal(str(r["amount"])) for r in rows if r["_section"] == "transactions"), Decimal(0))
    problems = []
    if pay_rows != pay_total:
        problems.append(f"payment rows {pay_rows} != summary {pay_total}")
    if chg_rows != chg_total:
        problems.append(f"transaction rows {chg_rows} != summary {chg_total}")
    if prev + pay_total + chg_total + interest != new:
        problems.append("summary does not add up to the total balance")
    if problems:
        raise ValueError("Apple Card PDF failed reconciliation: " + "; ".join(problems) + ".")

    if interest:
        end = max((r["date"] for r in rows), default=date.today())
        rows.append({
            "date": end,
            "raw_description": "Interest Charged",
            "display_name": "Interest Charged",
            "amount": float(-interest),
            "original_institution_category": None,
            "transaction_type": "fee",
            "_section": "interest",
        })
    for r in rows:
        r.pop("_section")
    return rows, float(prev), float(new)
