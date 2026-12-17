"""Discover Account Activity PDF parser.

The Account Activity PDF lists dated transactions only; it carries no opening or
closing balance, so there is nothing to reconcile against. The parser is
therefore strict about structure instead: every dated line must parse, the
activity period must be present, and every row must fall inside that period.
"""
from __future__ import annotations

import io
import re
from datetime import date, datetime
from decimal import Decimal

MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}

_PERIOD = re.compile(
    r"Activity Period: ([A-Z][a-z]{2}) (\d{1,2})(?:, (\d{4}))? - ([A-Z][a-z]{2}) (\d{1,2}), (\d{4})"
)
_DATED = re.compile(r"^\d{2}/\d{2}/\d{2} ")
_ROW = re.compile(
    r"^(\d{2}/\d{2}/\d{2}) (\d{2}/\d{2}/\d{2}) (.+?) \$ (-?[\d,]+\.\d\d)(?: (.+))?$"
)
_CONTINUATION = re.compile(r"^(?=\S*\d)[A-Za-z0-9]{5,}$")


def is_discover_activity_pdf(text: str) -> bool:
    return "Activity Period:" in text and "Post Date" in text and "Description" in text


def _period(text: str) -> tuple[date, date]:
    m = _PERIOD.search(text)
    if not m:
        raise ValueError("Discover PDF: activity period not found.")
    end = date(int(m.group(6)), MONTHS[m.group(4)], int(m.group(5)))
    start_year = int(m.group(3)) if m.group(3) else end.year
    start = date(start_year, MONTHS[m.group(1)], int(m.group(2)))
    if start > end:
        start = start.replace(year=start.year - 1)
    return start, end


def parse(raw_bytes: bytes):
    import pdfplumber

    with pdfplumber.open(io.BytesIO(raw_bytes)) as pdf:
        text = "\n".join((p.extract_text() or "") for p in pdf.pages)
    if not is_discover_activity_pdf(text):
        raise ValueError("Not a Discover account activity PDF.")
    start, end = _period(text)

    rows: list[dict] = []
    after_row = False
    for line in (ln.strip() for ln in text.splitlines()):
        if after_row and _CONTINUATION.match(line):
            # Long reference numbers wrap onto their own line; the CSV appends them.
            rows[-1]["raw_description"] += line
            rows[-1]["display_name"] = rows[-1]["raw_description"]
            after_row = False
            continue
        after_row = False
        if not _DATED.match(line):
            continue
        m = _ROW.match(line)
        if not m:
            raise ValueError("Discover PDF: could not parse a transaction line.")
        after_row = True
        trans = datetime.strptime(m.group(1), "%m/%d/%y").date()
        posted = datetime.strptime(m.group(2), "%m/%d/%y").date()
        if not (start <= posted <= end or start <= trans <= end):
            raise ValueError("Discover PDF: a transaction falls outside the activity period.")
        amount = -Decimal(m.group(4).replace(",", ""))  # Discover shows charges as positive
        desc = " ".join(m.group(3).split())
        rows.append({
            "date": trans,
            "raw_description": desc,
            "display_name": desc,
            "amount": float(amount),
            "original_institution_category": m.group(5) or None,
            "transaction_type": "payment" if amount > 0 else "charge",
        })
    if not rows:
        raise ValueError("Discover PDF: no transactions found.")
    return rows, None, None
