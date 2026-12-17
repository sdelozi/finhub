"""Make a private, layout-preserving fictional copy of a Citi card statement.

Usage (from backend/):
    python tools/make_fictional_citi.py SOURCE.pdf DEST.pdf [--seed N]

Merchant descriptions, amounts, balances, summary figures, name, address,
account digits and member id are replaced with fake values that still
reconcile. Logos, graphics, page structure and disclosure text are retained,
so the output is PRIVATE: keep it in a git-ignored folder. DEST.expected.csv
holds the generator's own model rows. Sources with interest, fees, or cash
advances are rejected (this tool does not model them).
"""

from __future__ import annotations

import argparse
import csv
import random
import re
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pymupdf  # noqa: E402

from parsers.citi_pdf import parse  # noqa: E402

MONEY_ANY = re.compile(r"[\d,]+\.\d\d")
MONEY_ONLY = re.compile(r"^\s*(?:minus|\+|-)?\$([\d,]+\.\d\d)\s*$")
WHOLE_DOLLARS = re.compile(r"^\s*\$([\d,]+)\s*$")
DATE_SPAN = re.compile(r"^\d{2}/\d{2}$")
SECTIONS = {
    "Payments, Credits and Adjustments": "credit",
    "Standard Purchases": "purchase",
    "Fees Charged": "fee",
    "Interest Charged": "interest",
}
MERCHANTS = [
    "FAKE GROCER", "SAMPLE DINER", "EXAMPLE FUEL", "FICTIONAL PHARMACY", "TEST HARDWARE",
    "DEMO COFFEE", "MOCK BOOKSTORE", "SAMPLE STREAMING", "FAKE PIZZA", "EXAMPLE MARKET",
]


def cents(value: str) -> int:
    return int((Decimal(value.replace(",", "")) * 100).to_integral_value())


def fmt(c: int) -> str:
    return f"{abs(c) / 100:,.2f}"


class Fictionalizer:
    def __init__(self, doc, seed, source_prev_zero):
        self.doc = doc
        self.rng = random.Random(seed)
        self.zero_prev = source_prev_zero
        self.edits = []  # (page, span, text, right_anchor)
        self.keyed = []  # (page, span, key)
        self.rows = []
        self.digits: set[str] = set()
        self.remit_seen = 0

    def edit(self, pno, span, text):
        self.edits.append((pno, span, text, span["bbox"][2] > 530))

    def collect(self):
        section = None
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
                if pno >= 2:
                    line = [s for s in line if s["bbox"][0] > 20]  # rotated margin id
                    if not line:
                        continue
                joined = " ".join(s["text"].strip() for s in line)
                if pno >= 2:
                    for label, name in SECTIONS.items():
                        if joined.startswith(label):
                            section = name
                if pno >= 2 and DATE_SPAN.match(line[0]["text"].strip()) and section in ("credit", "purchase"):
                    self.row(pno, line, section)
                elif pno == 0:
                    self.page0(pno, line, joined)
                else:
                    for s in line:
                        self.scrub(pno, s)

    def page0(self, pno, line, joined):
        money = [s for s in line if MONEY_ONLY.match(s["text"])]
        key = None
        if joined.startswith("New balance as of"):
            key = "new"
        elif joined.startswith("Minimum payment due:"):
            key = "minimum"
        elif joined.startswith("Previous balance"):
            key = "previous"
        elif joined.startswith("Payments "):
            key = "payments"
        elif re.match(r"^(Late Payment Warning:.*)?Credits\b", joined) or joined.startswith("Credits "):
            key = "credits"
        elif joined.startswith("Purchases "):
            key = "purchases"
        elif joined.startswith("New balance "):
            key = "new"
        elif joined.startswith(("Cash advances", "Fees ", "Interest ")):
            key = "zero"
        if "Payments" in joined and "minus" in joined and key is None:
            key = "payments"
        if len(money) == 2 and line[0]["bbox"][1] > 560:  # remittance stub: minimum, new
            self.keyed.append((pno, money[0], "minimum"))
            self.keyed.append((pno, money[1], "new"))
            for s in line:
                if s not in money:
                    self.scrub(pno, s)
            return
        for s in line:
            if s in money and key:
                self.keyed.append((pno, s, key))
            elif WHOLE_DOLLARS.match(s["text"]) and s["bbox"][0] > 500:
                self.keyed.append((pno, s, "limit" if s["bbox"][1] < 520 and not self.seen_limit() else "avail"))
            elif re.match(r"^\s*[\d,]{3,}\s*$", s["text"]) and 380 < s["bbox"][0] < 460:
                self.edit(pno, s, f"{self.rng.randint(1000, 40000):,} ")
            else:
                self.scrub(pno, s)

    def seen_limit(self):
        return any(k == "limit" for _, _, k in self.keyed)

    def scrub(self, pno, span):
        text = span["text"]
        new = text
        new = re.sub(r"SCOTT R DELOZIER", "JANE Q SAMPLE", new)
        new = re.sub(r"^(\s*)\d+ ASHLAND AVE", r"\g<1>123 FAKE STREET", new)
        if re.match(r"^\s*GRANITE CITY\s+IL\s+\d{5}-\d{4}\s*$", new):
            new = " SPRINGFIELD  IL  62701-0000"
        for m in re.finditer(r"ending in:? (\d{4})", new):
            self.digits.add(m.group(1))
        new = re.sub(r"(ending in:? )\d{4}", r"\g<1>4242", new)
        mm = re.search(r"Member ID: (\d+)", new)
        if mm:
            self.digits.add(mm.group(1))
            new = new.replace(mm.group(1), "".join(str(self.rng.randint(0, 9)) for _ in mm.group(1)))
        if "Includes $" in new:
            new = re.sub(r"\$[\d,]+", "$1,500", new, count=1)
        if new != text:
            self.edit(pno, span, new)

    def row(self, pno, line, section):
        dates = [s for s in line if DATE_SPAN.match(s["text"].strip())]
        desc_span, money = line[len(dates)], line[-1]
        if not MONEY_ONLY.match(money["text"]) or len(line) != len(dates) + 2:
            raise SystemExit("Unexpected row layout.")
        if cents(MONEY_ONLY.match(money["text"]).group(1)) == 0:
            return  # a $0.00 fee line stays as is
        if section == "credit":
            desc = desc_span["text"].strip()
            amount = self.rng.randint(2000, 90000)
            self.edit(pno, money, self.restyle(money["text"], fmt(amount)))
            self.rows.append({"desc": desc, "amount": amount, "section": "credit", "line": line})
            return
        desc = f"{self.rng.choice(MERCHANTS)} #{self.rng.randint(100, 999)} SPRINGFIELD IL"
        amount = self.rng.randint(150, 12000)
        self.edit(pno, desc_span, desc)
        self.edit(pno, money, self.restyle(money["text"], fmt(amount)))
        self.rows.append({"desc": desc, "amount": amount, "section": "purchase", "line": line})

    @staticmethod
    def restyle(original, number):
        return MONEY_ANY.sub(number, original, count=1)

    def finish(self):
        credits_total = sum(r["amount"] for r in self.rows if r["section"] == "credit")
        purchases = sum(r["amount"] for r in self.rows if r["section"] == "purchase")
        payments = sum(r["amount"] for r in self.rows
                       if r["section"] == "credit" and "PAYMENT" in r["desc"].upper())
        credits = credits_total - payments
        previous = 0 if self.zero_prev else self.rng.randint(payments + 5000, payments + 150000)
        new = previous - credits_total + purchases
        limit = ((max(new, 0) // 100000) + 3) * 100000
        values = {
            "previous": previous, "new": new, "payments": payments, "credits": credits,
            "purchases": purchases, "zero": 0, "limit": limit, "avail": limit - new,
            "minimum": min(new, 2500 + self.rng.randint(0, 3000)),
        }
        self.new_balance = new
        for pno, span, key in self.keyed:
            text = span["text"]
            if key == "zero":
                continue
            if WHOLE_DOLLARS.match(text):
                self.edit(pno, span, f" ${values[key] // 100:,} ")
            else:
                self.edit(pno, span, self.restyle(text, fmt(values[key])))

    def apply(self):
        by_page: dict[int, list] = {}
        for pno, span, text, right in self.edits:
            by_page.setdefault(pno, []).append((span, text, right))
        for pno, items in by_page.items():
            page = self.doc[pno]
            for span, _, _ in items:
                r = pymupdf.Rect(span["bbox"])
                page.add_redact_annot(pymupdf.Rect(r.x0 + 0.3, r.y0 + 0.5, r.x1 - 0.3, r.y1 - 0.5), fill=False)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
            for span, text, right in items:
                new = text.strip().replace("minus$", "-$")
                if not new:
                    continue
                font = "hebo" if "Bold" in span["font"] else "helv"
                size = span["size"]
                width = pymupdf.get_text_length(new, fontname=font, fontsize=size)
                trailing = pymupdf.get_text_length(" ", fontname=font, fontsize=size) if span["text"].endswith(" ") else 0
                lead = pymupdf.get_text_length(" ", fontname=font, fontsize=size) if span["text"].startswith(" ") else 0
                x = span["bbox"][2] - width - trailing if right else span["origin"][0] + lead
                c = span["color"]
                color = ((c >> 16 & 255) / 255, (c >> 8 & 255) / 255, (c & 255) / 255)
                page.insert_text((x, span["origin"][1] + 0.12), new, fontname=font, fontsize=size, color=color, overlay=False)


def squash(text):
    return "".join(text.split())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source", type=Path)
    ap.add_argument("dest", type=Path)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()

    src_rows, src_prev, _ = parse(args.source.read_bytes())
    if any(r["raw_description"] == "Interest Charged" for r in src_rows):
        raise SystemExit("Source has interest; not supported by this generator.")
    doc = pymupdf.open(args.source)
    fiction = Fictionalizer(doc, args.seed, src_prev == 0)
    fiction.collect()
    fiction.finish()
    fiction.apply()
    doc.save(args.dest, garbage=3, deflate=True)

    rows, _, end_balance = parse(args.dest.read_bytes())
    got = [(squash(r["raw_description"]), f"{r['amount']:.2f}") for r in rows]
    want = [(squash(r["desc"]),
             f"{(r['amount'] if r['section'] == 'credit' else -r['amount']) / 100:.2f}")
            for r in fiction.rows]
    if got != want:
        diffs = [(g, w) for g, w in zip(got, want) if g != w][:2]
        raise SystemExit(f"Fictional copy does not parse as modelled ({len(got)} vs {len(want)}): {diffs}")
    if abs(end_balance - fiction.new_balance / 100) > 0.005:
        raise SystemExit("Ending balance mismatch.")

    text = "".join(p.get_text() for p in pymupdf.open(args.dest))

    def large_amounts(t):
        return {m for m in re.findall(r"([\d,]+\.\d\d)(?! ?%)", t) if cents(m) >= 1000}

    shared = large_amounts("".join(p.get_text() for p in pymupdf.open(args.source))) & large_amounts(text)
    if shared:
        raise SystemExit(f"Leak check failed: {len(shared)} real amount(s) remain; try another --seed.")
    sensitive = ["DELOZIER", "ASHLAND", "GRANITE", "SCOTT R", *(fiction.digits - {"4242"})]
    leaks = [s for s in sensitive if s.lower() in text.lower()
             and not (s.isdigit() and not re.search(rf"(?<!\d){s}(?!\d)", text))]
    if leaks:
        raise SystemExit(f"Leak check failed: {len(leaks)} sensitive value(s) remain.")

    with args.dest.with_suffix(".expected.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "description", "amount", "transaction_type"])
        w.writeheader()
        for r, parsed in zip(fiction.rows, rows):
            w.writerow({"date": parsed["date"].isoformat(), "description": r["desc"],
                        "amount": f"{parsed['amount']:.2f}", "transaction_type": parsed["transaction_type"]})
    print(f"{args.dest.name}: {len(rows)} rows, reconciles, leak check passed")


if __name__ == "__main__":
    main()
