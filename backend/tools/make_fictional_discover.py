"""Make a private, layout-preserving fictional copy of a Discover Account Activity PDF.

Usage (from backend/):
    python tools/make_fictional_discover.py SOURCE.pdf DEST.pdf [--seed N]

Merchant descriptions, amounts, reference numbers, name, address, phone and
account digits are replaced with fake values. Dates, categories, graphics and
disclosure text are retained, so the output is PRIVATE: keep it in a git-ignored
folder. DEST.expected.csv holds the generator's own model rows. Discover
activity PDFs carry no balances, so there is no reconciliation to preserve.
"""

from __future__ import annotations

import argparse
import csv
import random
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pymupdf  # noqa: E402

from parsers.discover_pdf import parse  # noqa: E402

DATE_SPAN = re.compile(r"^\d{2}/\d{2}/\d{2}$")
CONTINUATION = re.compile(r"^(?=\S*\d)[A-Za-z0-9]{5,}$")
PAY_WORDS = re.compile(r"PAYMENT|THANK YOU", re.I)
MERCHANTS = [
    "FAKE GROCER", "SAMPLE DINER", "EXAMPLE FUEL", "FICTIONAL PHARMACY", "TEST HARDWARE",
    "DEMO COFFEE", "MOCK BOOKSTORE", "SAMPLE STREAMING", "FAKE PIZZA", "EXAMPLE MARKET",
]
FAKE_NAME_LINE = "JANE Q SAMPLE | Acct ending 4242 "
FAKE_ADDRESS = "123 FAKE STREET, SPRINGFIELD, IL 62701-0000"
FAKE_PHONE = "(555) 555-0100"


def squash(text):
    return "".join(text.split())


class Fictionalizer:
    def __init__(self, doc, seed):
        self.doc = doc
        self.rng = random.Random(seed)
        self.edits = []  # (page, span, new_text)
        self.rows = []
        self.acct_digits = set()
        self.after_row = False

    def edit(self, pno, span, text):
        self.edits.append((pno, span, text))

    def collect(self):
        for pno, page in enumerate(self.doc):
            spans = [
                s for b in page.get_text("dict")["blocks"] for l in b.get("lines", [])
                for s in l["spans"] if s["text"].strip()
            ]
            lines: list[list[dict]] = []
            for s in sorted(spans, key=lambda s: (round(s["bbox"][1]), s["bbox"][0])):
                if lines and abs(lines[-1][0]["bbox"][1] - s["bbox"][1]) <= 2.5:
                    lines[-1].append(s)
                else:
                    lines.append([s])
            for line in lines:
                line.sort(key=lambda s: s["bbox"][0])
                self.handle_line(pno, line)

    def handle_line(self, pno, line):
        first = line[0]
        text = first["text"].strip()
        joined = " ".join(s["text"].strip() for s in line)
        if len(line) >= 5 and DATE_SPAN.match(text) and DATE_SPAN.match(line[1]["text"].strip()):
            self.row(pno, line)
            self.after_row = True
            return
        if self.after_row and len(line) == 1 and CONTINUATION.match(text):
            fake = "".join(self.rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789") for _ in text)
            self.edit(pno, first, fake)
            self.rows[-1]["description"] += fake
            self.after_row = False
            return
        self.after_row = False
        if pno == 0 and "Acct" in joined and "|" in joined:
            self.acct_digits.update(re.findall(r"\d{4}", joined))
            self.edit(pno, first, FAKE_NAME_LINE)
        elif pno == 0 and re.match(r"^\d+ .*, [A-Z]{2} \d{5}", joined):
            self.edit(pno, first, FAKE_ADDRESS)
        elif pno == 0 and re.match(r"^\(\d{3}\) \d{3}-\d{4}$", joined):
            self.edit(pno, first, FAKE_PHONE)

    def row(self, pno, line):
        desc_span, dollar, amount_span = line[2], line[3], line[4]
        category = line[5] if len(line) > 5 else None
        credit = amount_span["text"].strip().startswith("-")
        orig_desc = desc_span["text"].strip()
        desc = orig_desc if (credit and PAY_WORDS.search(orig_desc)) else (
            f"{self.rng.choice(MERCHANTS)} #{self.rng.randint(100, 999)} SPRINGFIELD IL")
        amount = self.rng.randint(2000, 90000) if credit else self.rng.randint(150, 12000)
        self.edit(pno, desc_span, desc)
        self.edit(pno, amount_span, f"{'-' if credit else ''}{amount / 100:,.2f}")
        trans = datetime.strptime(line[0]["text"].strip(), "%m/%d/%y").date()
        self.rows.append({
            "date": trans.isoformat(), "description": desc,
            "amount": f"{amount / 100 if credit else -amount / 100:.2f}",
            "transaction_type": "payment" if credit else "charge",
            "category": category["text"].strip() if category else "",
        })

    def apply(self):
        by_page: dict[int, list] = {}
        for pno, span, text in self.edits:
            by_page.setdefault(pno, []).append((span, text))
        for pno, items in by_page.items():
            page = self.doc[pno]
            for span, _ in items:
                r = pymupdf.Rect(span["bbox"])
                page.add_redact_annot(pymupdf.Rect(r.x0 + 0.3, r.y0 + 0.5, r.x1 - 0.3, r.y1 - 0.5), fill=False)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
            for span, text in items:
                c = span["color"]
                color = ((c >> 16 & 255) / 255, (c >> 8 & 255) / 255, (c & 255) / 255)
                page.insert_text((span["origin"][0], span["origin"][1]), text.strip(),
                                 fontname="helv", fontsize=span["size"], color=color)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source", type=Path)
    ap.add_argument("dest", type=Path)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()

    parse(args.source.read_bytes())  # the source must already parse
    doc = pymupdf.open(args.source)
    fiction = Fictionalizer(doc, args.seed)
    fiction.collect()
    fiction.apply()
    doc.save(args.dest, garbage=3, deflate=True)

    rows, _, _ = parse(args.dest.read_bytes())
    got = [(squash(r["raw_description"]), f"{r['amount']:.2f}", r["transaction_type"],
            r["original_institution_category"] or "") for r in rows]
    want = [(squash(r["description"]), r["amount"], r["transaction_type"], r["category"])
            for r in fiction.rows]
    if got != want:
        diffs = [(g, w) for g, w in zip(got, want) if g != w][:2]
        raise SystemExit(f"Fictional copy does not parse as modelled ({len(got)} vs {len(want)}): {diffs}")

    sensitive = ["DELOZIER", "ASHLAND", "GRANITE", "SCOTT", *fiction.acct_digits - {"4242"}]
    text = "".join(p.get_text() for p in pymupdf.open(args.dest))
    leaks = [s for s in sensitive if s.lower() in text.lower()]
    if leaks:
        raise SystemExit(f"Leak check failed: {len(leaks)} sensitive value(s) remain.")

    with args.dest.with_suffix(".expected.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "description", "amount", "transaction_type"])
        w.writeheader()
        for r in fiction.rows:
            w.writerow({k: r[k] for k in ("date", "description", "amount", "transaction_type")})
    print(f"{args.dest.name}: {len(rows)} rows, parses as modelled, leak check passed")


if __name__ == "__main__":
    main()
