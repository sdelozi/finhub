"""Make a private, layout-preserving fictional copy of a Chase card statement.

Usage (from backend/):
    python tools/make_fictional_chase.py SOURCE.pdf DEST.pdf [--seed N]

Merchant descriptions, amounts, balances, summary figures, rewards rows, name,
address, account digits, order numbers and mail codes are replaced with fake
values that still reconcile. Logos, graphics, page structure and disclosure
text are retained, so the output is PRIVATE: keep it in a git-ignored folder.
DEST.expected.csv holds the generator's own model rows. Sources with interest,
fees, cash advances or balance transfers are rejected.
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

from parsers.chase_pdf import parse  # noqa: E402

MONEY_ANY = re.compile(r"[\d,]*\.\d\d")
MONEY_ONLY = re.compile(r"^\s*(?:minus|\+|-)?\$([\d,]+\.\d\d)\s*$")
WHOLE_DOLLARS = re.compile(r"^\s*\$([\d,]+)\s*$")
ROW_AMOUNT = re.compile(r"^\s*-?[\d,]*\.\d\d\s*$")
DATE_SPAN = re.compile(r"^\d{2}/\d{2}\s*$")
ORDER = re.compile(r"\d{3}-\d{7}-\d{7}")
KEEP_FOOTER = re.compile(r"BOX|WILMINGTON|CAROL|Statement Date|Page \d")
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

    def edit(self, pno, span, text, right=False):
        self.edits.append((pno, span, text, right))

    def rand_digits(self, text):
        return re.sub(r"\d", lambda m: str(self.rng.randint(0, 9)), text)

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
            summary = []
            self.prev_y = next(
                (s["bbox"][1] for s in spans if s["text"].startswith("Previous Balance") and s["bbox"][0] < 30),
                0,
            ) if pno == 0 else None
            for line in lines:
                line.sort(key=lambda s: s["bbox"][0])
                joined = " ".join(s["text"].strip() for s in line)
                compact = re.sub(r"(.)\1", r"\1", joined) if joined.isupper() else joined
                if "Totals Year-to-Date" in joined or compact.strip() == "INTEREST CHARGES":
                    section = None
                elif joined == "PAYMENTS AND OTHER CREDITS":
                    section = "credit"
                elif joined == "PURCHASE":
                    section = "purchase"
                elif joined == "PURCHASES AND REDEMPTIONS":
                    section = "points"
                if pno == 0:
                    self.page0(pno, line, summary)
                elif section and DATE_SPAN.match(line[0]["text"]):
                    self.row(pno, line, section)
                else:
                    for s in line:
                        self.scrub(pno, s)
            if pno == 0:
                self.finish_summary(summary)

    def page0(self, pno, line, summary):
        for s in line:
            text, (x0, y0) = s["text"], s["bbox"][:2]
            if MONEY_ONLY.match(text):
                if 200 < x0 < 260 and self.prev_y - 3 <= y0 and len(summary) < 8:
                    summary.append(s)
                elif 150 < x0 < 180 and 55 < y0 < 70:
                    self.keyed.append((pno, s, "new"))
                elif 150 < x0 < 180 and 85 < y0 < 95:
                    self.keyed.append((pno, s, "minimum"))
                elif x0 > 465 and 810 < y0 < 825:
                    self.keyed.append((pno, s, "new"))
                elif x0 > 465 and 825 <= y0 < 840:
                    self.keyed.append((pno, s, "minimum"))
                elif cents(MONEY_ONLY.match(text).group(1)) != 0:
                    raise SystemExit("Unexpected nonzero amount on page 1.")
            elif WHOLE_DOLLARS.match(text) and 200 < x0 < 260 and s["bbox"][2] > 240 and y0 > self.prev_y:
                self.keyed.append((pno, s, "credit_line"))
            elif WHOLE_DOLLARS.match(text) and 200 < x0 < 230 and s["bbox"][2] < 235:
                self.edit(pno, s, f" ${self.rng.randint(300, 900)} ")
            else:
                self.scrub(pno, s)

    def scrub(self, pno, span):
        text = span["text"]
        new = text
        new = re.sub(r"SCOTT R DELOZIER", "JANE Q SAMPLE", new)
        new = re.sub(r"^(\s*)\d+ ASHLAND AVE", r"\g<1>123 FAKE STREET", new)
        new = re.sub(r"^(\s*)GRANITE CITY(\s+)IL", r"\g<1>SPRINGFIELD\g<2>IL", new)
        for m in re.finditer(r"(?:XXXX )+(\d{4})", new):
            self.digits.add(m.group(1))
        new = re.sub(r"((?:XXXX )+)\d{4}", r"\g<1>4242", new)
        for m in ORDER.finditer(new):
            self.digits.add(m.group(0))
        new = ORDER.sub(lambda m: self.rand_digits(m.group(0)), new)
        bottom = span["bbox"][1] > (725 if pno == 0 else 970)
        if bottom and not KEEP_FOOTER.search(new) and not re.search(r"Chase|chase|CARDMEMBER|STREET", new):
            for m in re.finditer(r"\d{5,}", new):
                self.digits.add(m.group(0))
            new = re.sub(r"\d{5,}", lambda m: self.rand_digits(m.group(0)), new)
        if span["font"].startswith(("F10", "F12")) or re.fullmatch(r"[A-Z][A-Z\d]{15,}", text.strip()):
            new = " "
        if new != text:
            self.edit(pno, span, new)

    def row(self, pno, line, section):
        date_span, rest = line[0], line[1:]
        if section == "points":
            if len(rest) != 3:
                raise SystemExit("Unexpected rewards row layout.")
            desc_span, amount_span, points_span = rest
            amount = self.rng.randint(100, 4000)
            self.edit(pno, desc_span, f"  {self.rng.choice(MERCHANTS)} SAMPLE SVCS     800-555-0100 WA")
            self.edit(pno, amount_span, self.restyle(amount_span["text"], fmt(amount)), True)
            self.edit(pno, points_span, f"{amount:,}", True)
            return
        if len(rest) != 2 or not ROW_AMOUNT.match(rest[1]["text"]):
            raise SystemExit("Unexpected row layout.")
        desc_span, money = rest
        if section == "credit":
            amount = self.rng.randint(2000, 90000)
            self.edit(pno, money, self.restyle(money["text"], fmt(amount)), True)
            self.rows.append({"desc": desc_span["text"].strip(), "amount": amount, "section": "credit"})
            return
        desc = f"{self.rng.choice(MERCHANTS)} #{self.rng.randint(100, 999)} SPRINGFIELD IL"
        amount = self.rng.randint(150, 12000)
        self.edit(pno, desc_span, desc)
        self.edit(pno, money, self.restyle(money["text"], fmt(amount)), True)
        self.rows.append({"desc": desc, "amount": amount, "section": "purchase"})

    @staticmethod
    def restyle(original, number):
        return MONEY_ANY.sub(number, original, count=1)

    def finish_summary(self, summary):
        if len(summary) != 8:
            raise SystemExit(f"Expected 8 summary figures, found {len(summary)}.")
        for key, span in zip(
            ["previous", "payments", "purchases", "cash", "transfers", "fees", "interest", "new"],
            sorted(summary, key=lambda s: s["bbox"][1]),
        ):
            if key in ("cash", "transfers", "fees", "interest") and \
                    cents(MONEY_ONLY.match(span["text"]).group(1)) != 0:
                raise SystemExit(f"Source has a nonzero {key} total; not supported.")
            self.keyed.append((0, span, key))

    def finish(self):
        credits = sum(r["amount"] for r in self.rows if r["section"] == "credit")
        purchases = sum(r["amount"] for r in self.rows if r["section"] == "purchase")
        previous = 0 if self.zero_prev else self.rng.randint(credits + 5000, credits + 150000)
        new = previous - credits + purchases
        limit = ((max(new, 0) // 100000) + 3) * 100000
        values = {
            "previous": previous, "new": new, "payments": credits, "purchases": purchases,
            "cash": 0, "transfers": 0, "fees": 0, "interest": 0,
            "minimum": min(new, 2500 + self.rng.randint(0, 3000)),
        }
        self.new_balance = new
        credit_lines = sorted((k for k in self.keyed if k[2] == "credit_line"), key=lambda k: k[1]["bbox"][1])
        line_values = [limit, limit - new, limit // 10, limit // 10]
        for (pno, span, _), v in zip(credit_lines, line_values):
            self.edit(pno, span, f" ${v // 100:,} ")
        for pno, span, key in self.keyed:
            if key == "credit_line":
                continue
            self.edit(pno, span, self.restyle(span["text"], fmt(values[key])), True)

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
                font = "hebo" if "Bold" in span["font"] or span["size"] < 4 else "helv"
                size = span["size"]
                if size < 4:  # text drawn through a scaling matrix; derive the real size from the box width
                    old = span["text"].strip()
                    size = (span["bbox"][2] - span["bbox"][0]) / pymupdf.get_text_length(old, fontname=font, fontsize=1)
                width = pymupdf.get_text_length(new, fontname=font, fontsize=size)
                trailing = pymupdf.get_text_length(" ", fontname=font, fontsize=size) if span["text"].endswith(" ") else 0
                lead = pymupdf.get_text_length(" ", fontname=font, fontsize=size) if span["text"].startswith(" ") else 0
                x = span["bbox"][2] - width - trailing if right else span["origin"][0] + lead
                c = span["color"]
                color = ((c >> 16 & 255) / 255, (c >> 8 & 255) / 255, (c & 255) / 255)
                page.insert_text((x, span["origin"][1] + 0.12), new, fontname=font, fontsize=size, color=color, overlay=pno == 0)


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
    edited = {(p, tuple(s["bbox"])) for p, s, _, _ in fiction.edits}
    kept = " ".join(
        s["text"] for pno, page in enumerate(doc)
        for b in page.get_text("dict")["blocks"] for l in b.get("lines", []) for s in l["spans"]
        if (pno, tuple(s["bbox"])) not in edited
    )
    source_text = "".join(p.get_text() for p in doc)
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
        return {m for m in re.findall(r"(?<![\d,.])([\d,]+\.\d\d)(?! ?%)", t) if cents(m) >= 1000}

    shared = (large_amounts(source_text) & large_amounts(text)) - large_amounts(kept)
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
