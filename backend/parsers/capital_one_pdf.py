"""Capital One Savor PDF statement parser with exact reconciliation."""
from __future__ import annotations

import io
import re
from datetime import date
from decimal import Decimal

MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}

_PERIOD = re.compile(r"^([A-Z][a-z]{2}) (\d{1,2}), (\d{4}) - ([A-Z][a-z]{2}) (\d{1,2}), (\d{4}) \|", re.M)
_ROW = re.compile(
    r"^([A-Z][a-z]{2}) (\d{1,2}) ([A-Z][a-z]{2}) (\d{1,2}) (.+?) (- )?\$([\d,]+\.\d\d)$"
)
_INTEREST_ROW = re.compile(r"^(Interest Charge on .+?) (- )?\$([\d,]+\.\d\d)$")
_SUMMARY = {
    "previous": r"Previous Balance \$([\d,]+\.\d\d)",
    "payments": r"Payments - \$([\d,]+\.\d\d)",
    "other_credits": r"Other Credits (- )?\$([\d,]+\.\d\d)",
    "transactions": r"Transactions \+ \$([\d,]+\.\d\d)",
    "cash_advances": r"Cash Advances \+ \$([\d,]+\.\d\d)",
    "fees": r"Fees Charged \+ \$([\d,]+\.\d\d)",
    "interest": r"Interest Charged \+ \$([\d,]+\.\d\d)",
    "new": r"New Balance = \$([\d,]+\.\d\d)",
}


def is_capital_one_savor_pdf(text: str) -> bool:
    return "Savor Credit Card" in text and "Billing Cycle" in text


def _dec(s: str) -> Decimal:
    return Decimal(s.replace(",", ""))


def _summary(lines: list[str]) -> dict[str, Decimal]:
    found: dict[str, Decimal] = {}
    for line in lines:
        for key, pat in _SUMMARY.items():
            m = re.search(pat, line)
            if m and key not in found:
                found[key] = _dec(m.group(m.lastindex))
    missing = set(_SUMMARY) - set(found)
    if missing:
        raise ValueError(
            "Capital One PDF: account summary is missing " + ", ".join(sorted(missing)) + "."
        )
    return found


def _resolve_dates(row_match, start: date, end: date) -> date:
    """Resolve the transaction date; the post date must fall inside the cycle."""
    t_month, t_day, p_month, p_day = (
        row_match.group(1), int(row_match.group(2)), row_match.group(3), int(row_match.group(4)),
    )
    if t_month not in MONTHS or p_month not in MONTHS:
        raise ValueError(f"Capital One PDF: bad month in '{row_match.group(0)[:12]}'.")
    posted = None
    for year in (start.year, end.year):
        try:
            candidate = date(year, MONTHS[p_month], p_day)
        except ValueError:
            continue
        if start <= candidate <= end:
            posted = candidate
    if posted is None:
        raise ValueError(f"Capital One PDF: post date '{p_month} {p_day}' is outside the billing cycle.")
    year = posted.year if MONTHS[t_month] <= posted.month else posted.year - 1
    return date(year, MONTHS[t_month], t_day)

def parse(raw_bytes: bytes):
    import pdfplumber

    pages: list[str] = []
    with pdfplumber.open(io.BytesIO(raw_bytes)) as pdf:
        for page in pdf.pages:
            pages.append(page.extract_text() or "")
    text = "\n".join(pages)
    if not is_capital_one_savor_pdf(text):
        raise ValueError("Not a Capital One Savor statement PDF.")
    lines = [ln.strip() for ln in text.splitlines()]

    m = _PERIOD.search(text)
    if not m:
        raise ValueError("Capital One PDF: billing cycle dates not found.")
    start = date(int(m.group(3)), MONTHS[m.group(1)], int(m.group(2)))
    end = date(int(m.group(6)), MONTHS[m.group(4)], int(m.group(5)))
    summary = _summary(lines)

    rows: list[dict] = []
    section = None
    interest = Decimal(0)
    for line in lines:
        if line.startswith("Totals Year-to-Date"):
            break
        if "Payments, Credits and Adjustments" in line and ":" in line:
            section = "credits"
            continue
        if re.search(r"#\d+: Transactions$", line) or line.startswith("Transactions (Continued)"):
            section = "transactions"
            continue
        if line == "Fees":
            section = "fees"
            continue
        if line == "Interest Charged":
            section = "interest"
            continue
        if section is None:
            continue
        im = _INTEREST_ROW.match(line)
        if im and section == "interest":
            amt = _dec(im.group(3))
            interest += -amt if im.group(2) else amt
            continue
        rm = _ROW.match(line)
        if not rm or rm.group(1) not in MONTHS:
            continue
        amt = _dec(rm.group(7))
        if rm.group(6):
            signed = amt  # credit/payment: reduces the balance owed
        else:
            signed = -amt  # charge
        desc = " ".join(rm.group(5).split())
        txn_type = "fee" if section == "fees" else ("payment" if signed > 0 else "charge")
        rows.append({
            "date": _resolve_dates(rm, start, end),
            "raw_description": desc,
            "display_name": desc,
            "amount": float(signed),
            "original_institution_category": None,
            "transaction_type": txn_type,
            "_section": section,
        })
        if section == "interest":
            interest += -signed

    def total(pred) -> Decimal:
        return sum((-Decimal(str(r["amount"])) for r in rows if pred(r)), Decimal(0))

    # Interest rows carry no dates, so fold them in as synthetic rows only when present.
    if interest:
        rows.append({
            "date": end,
            "raw_description": "Interest Charged",
            "display_name": "Interest Charged",
            "amount": float(-interest),
            "original_institution_category": None,
            "transaction_type": "fee",
            "_section": "interest_total",
        })

    credits = sum((Decimal(str(r["amount"])) for r in rows if r["_section"] == "credits"), Decimal(0))
    charges = total(lambda r: r["_section"] == "transactions")
    fee_sum = total(lambda r: r["_section"] == "fees")
    expected_credits = summary["payments"] + summary["other_credits"]
    problems = []
    if credits != expected_credits:
        problems.append(f"credits {credits} != summary {expected_credits}")
    if charges != summary["transactions"] + summary["cash_advances"]:
        problems.append(f"charges {charges} != summary {summary['transactions'] + summary['cash_advances']}")
    if fee_sum != summary["fees"]:
        problems.append(f"fees {fee_sum} != summary {summary['fees']}")
    if interest != summary["interest"]:
        problems.append(f"interest {interest} != summary {summary['interest']}")
    if (summary["previous"] - summary["payments"] - summary["other_credits"]
            + summary["transactions"] + summary["cash_advances"]
            + summary["fees"] + summary["interest"]) != summary["new"]:
        problems.append("summary does not add up to the new balance")
    if problems:
        raise ValueError("Capital One PDF failed reconciliation: " + "; ".join(problems) + ".")

    for r in rows:
        r.pop("_section")
    return rows, float(summary["previous"]), float(summary["new"])
