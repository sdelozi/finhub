"""Parser checks against private fictional copies of real statements.

The PDFs live in the git-ignored pdfParseExample/ folder (see
tools/make_fictional_statement.py); tests skip when none are present.
"""

import csv
from pathlib import Path

import pytest

from parsers import detect_and_parse

FOLDER = Path(__file__).resolve().parents[2] / "pdfParseExample"
PDFS = sorted(FOLDER.glob("PRIVATE_fictional_1ma-*.pdf")) + sorted(FOLDER.glob("PRIVATE_fictional_cap1-*.pdf")) + sorted(FOLDER.glob("PRIVATE_fictional_apple-*.pdf")) + sorted(FOLDER.glob("PRIVATE_fictional_disc-*.pdf")) + sorted(FOLDER.glob("PRIVATE_fictional_citi-*.pdf")) + sorted(FOLDER.glob("PRIVATE_fictional_chase-*.pdf"))


def squash(text):
    return "".join(text.split())


@pytest.mark.skipif(not PDFS, reason="no private fictional statements present")
@pytest.mark.parametrize("pdf", PDFS, ids=lambda p: p.stem)
def test_private_fictional_statement_matches_expected_csv(pdf):
    _, rows, _, _ = detect_and_parse(pdf.name, pdf.read_bytes())
    with pdf.with_suffix(".expected.csv").open(encoding="utf-8", newline="") as file:
        expected = list(csv.DictReader(file))

    got = [
        (r["date"].isoformat(), squash(r["raw_description"]), f"{r['amount']:.2f}", r["transaction_type"])
        for r in rows
    ]
    want = [
        (r["date"], squash(r["description"]), r["amount"], r["transaction_type"])
        for r in expected
    ]
    assert got == want
