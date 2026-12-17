"""
Parser package — auto-detects statement source and delegates to the correct parser.
"""
from __future__ import annotations

import io
import re
from typing import Any

import chardet

from parsers.discover import parse as parse_discover
from parsers.capital_one import parse as parse_capital_one
from parsers.apple_card_pdf import is_apple_card_pdf, parse as parse_apple_card_pdf
from parsers.citi_pdf import is_citi_card_pdf, parse as parse_citi_pdf
from parsers.chase_pdf import is_chase_card_pdf, parse as parse_chase_pdf
from parsers.discover_pdf import is_discover_activity_pdf, parse as parse_discover_pdf
from parsers.capital_one_pdf import is_capital_one_savor_pdf, parse as parse_capital_one_pdf
from parsers.first_midamerica import parse as parse_first_midamerica

ACCOUNT_MAP: dict[str, dict[str, Any]] = {
    "Chase Prime Visa": {"account_type": "credit_card"},
    "Discover": {
        "account_type": "credit_card",
        "parser": parse_discover,
    },
    "Apple Card": {"account_type": "credit_card"},
    "Capital One Savor": {
        "account_type": "credit_card",
        "parser": parse_capital_one,
    },
    "Citi": {"account_type": "credit_card"},
    "1st MidAmerica CU": {
        "account_type": "bank_account",
        "parser": parse_first_midamerica,
    },
}


def _decode_bytes(raw: bytes) -> str:
    """Detect encoding and return decoded string."""
    detected = chardet.detect(raw)
    encoding = detected.get("encoding") or "utf-8"
    return raw.decode(encoding, errors="replace")


def _detect_account_by_headers(text: str) -> str | None:
    """Inspect the first few lines of CSV text to match column headers."""
    first_2k = text[:2048].lower()
    first_line = first_2k.splitlines()[0].strip() if first_2k.strip() else ""
    # Capital One: has "Card No." column
    if "card no." in first_2k and "posted date" in first_2k:
        return "Capital One Savor"
    # Discover: "Trans. Date"
    if "trans. date" in first_2k:
        return "Discover"
    # 1st MidAmerica CSV export: Date, Description, Amount, Balance
    if first_line.replace(" ", "") == "date,description,amount,balance":
        return "1st MidAmerica CU"
    return None


def _pdf_text(raw_bytes: bytes, max_pages: int = 2) -> str:
    import pdfplumber

    try:
        with pdfplumber.open(io.BytesIO(raw_bytes)) as pdf:
            return "\n".join((p.extract_text() or "") for p in pdf.pages[:max_pages])
    except Exception as exc:
        raise ValueError(f"Could not read PDF: {exc}") from exc


def _parse_midamerica_pdf(raw_bytes: bytes):
    return parse_first_midamerica(raw_bytes, is_pdf=True)


_PDF_PARSERS = {
    "1st MidAmerica CU": _parse_midamerica_pdf,
    "Capital One Savor": parse_capital_one_pdf,
    "Apple Card": parse_apple_card_pdf,
    "Discover": parse_discover_pdf,
    "Citi": parse_citi_pdf,
    "Chase Prime Visa": parse_chase_pdf,
}


def _detect_pdf_account(raw_bytes: bytes) -> str:
    """Identify the PDF's institution from its content, never its file name."""
    text = _pdf_text(raw_bytes)
    if is_capital_one_savor_pdf(text):
        return "Capital One Savor"
    if is_apple_card_pdf(text):
        return "Apple Card"
    if is_discover_activity_pdf(text):
        return "Discover"
    if is_citi_card_pdf(text):
        return "Citi"
    if is_chase_card_pdf(text):
        return "Chase Prime Visa"
    if "Interest Checking" in text or re.search(r"Statement For:", text):
        return "1st MidAmerica CU"
    raise ValueError(
        "Unrecognized or unsupported PDF statement. Supported PDFs: "
        "1st MidAmerica checking, Capital One Savor, Apple Card, Discover, Citi, Chase."
    )


def detect_and_parse(filename: str, raw_bytes: bytes):
    """
    Detect the account source and parse the file.
    Returns (account_name, parsed_rows, starting_balance, ending_balance).
    Each parsed_row is a dict with keys:
        date (date), raw_description (str), display_name (str), amount (float),
        original_institution_category (str|None), transaction_type (str)
    """
    is_pdf = filename.lower().endswith(".pdf")

    if is_pdf:
        account_name = _detect_pdf_account(raw_bytes)
        rows, start_bal, end_bal = _PDF_PARSERS[account_name](raw_bytes)
        return account_name, rows, start_bal, end_bal

    is_ofx = filename.lower().endswith((".ofx", ".qfx"))

    if is_ofx:
        # Only the bank account uses OFX
        account_name = "1st MidAmerica CU"
        info = ACCOUNT_MAP[account_name]
        rows, start_bal, end_bal = info["parser"](raw_bytes, is_ofx=True)
        return account_name, rows, start_bal, end_bal

    text = _decode_bytes(raw_bytes)

    account_name = _detect_account_by_headers(text)
    if account_name is None:
        raise ValueError(
            f"Could not identify '{filename}' from its contents. Supported non-PDF files: "
            "Discover and Capital One CSV, 1st MidAmerica OFX/QFX."
        )

    info = ACCOUNT_MAP[account_name]
    rows, start_bal, end_bal = info["parser"](text)
    return account_name, rows, start_bal, end_bal
