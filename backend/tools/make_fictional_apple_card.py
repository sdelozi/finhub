"""Make a private, layout-preserving fictional copy of an Apple Card statement.

Usage (from backend/):
    python tools/make_fictional_apple_card.py SOURCE.pdf DEST.pdf [--seed N]

Merchant descriptions, amounts, balances, totals, Daily Cash, name, email and
bank-account digits are replaced with fake values that still reconcile. Logos,
graphics, page structure and disclosure text are retained, so the output is
PRIVATE: keep it in a git-ignored folder. DEST.expected.csv holds the
generator's own model rows.
"""

from __future__ import annotations

import argparse
import csv
import random
import re
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pymupdf  # noqa: E402

from parsers.apple_card_pdf import parse  # noqa: E402

MONEY_ONLY = re.compile(r"^\s*-?\$([\d,]+\.\d\d)\s*$")
MONEY_ANY = re.compile(r"[\d,]+\.\d\d")
DATE_SPAN = re.compile(r"^\d{2}/\d{2}/\d{4}$")
WHOLE_DOLLARS = re.compile(r"^\s*\$([\d,]+)\s*$")
MONTHS_TEXT = re.compile(r"^(\d+) (months?|years?)$")
PCT = re.compile(r"^-?(\d+)%$")

MERCHANTS = [
    "FAKE GROCER", "SAMPLE DINER", "EXAMPLE FUEL", "FICTIONAL PHARMACY", "TEST HARDWARE",
    "DEMO COFFEE", "MOCK BOOKSTORE", "SAMPLE STREAMING", "FAKE PIZZA", "EXAMPLE MARKET",
]
FAKE_NAME, FAKE_EMAIL = "Jane Sample", "jane.sample@example.com"


def cents(value: str) -> int:
    return int((Decimal(value.replace(",", "")) * 100).to_integral_value())


def fmt(c: int) -> str:
    return f"{abs(c) / 100:,.2f}"


class Fictionalizer:
    def __init__(self, doc, seed):
        self.doc = doc
        self.rng = random.Random(seed)
        self.valmap: dict[str, str] = {}
        self.edits = []  # (page, span, new_text, right_anchor)
        self.rows = []
        self.keyed = []  # (page, span, key)
        self.bank_digits: set[str] = set()
        self.last_return = 0

    def fake_money(self, original: str) -> str:
        if original in self.valmap:
            return self.valmap[original]
        c = cents(original)
        if c == 0:
            out = original
        else:
            digits = len(str(abs(c) // 100))
            low = 10 ** (digits - 1) if digits > 1 else 1
            out = f"{self.rng.randint(low, 10 ** digits - 1):,}.{self.rng.randint(0, 99):02d}"
        self.valmap[original] = out
        return out

    def fake_desc(self):
        return (f"{self.rng.choice(MERCHANTS)} #{self.rng.randint(100, 999)} "
                f"{self.rng.randint(100, 999)} MAIN ST SPRINGFIELD 62701 IL USA")

    def edit(self, pno, span, text):
        x1 = span["bbox"][2]
        right = x1 > 530 or 440 < x1 < 470
        self.edits.append((pno, span, text, right))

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
                joined = " ".join(s["text"].strip() for s in line)
                if joined in ("Payments", "Transactions", "Daily Cash", "Interest Charged"):
                    section = {"Payments": "payments", "Transactions": "transactions"}.get(joined)
                    self.in_interest = joined == "Interest Charged"
                    continue
                self.handle_line(pno, line, joined, section)

    def handle_line(self, pno, line, joined, section):
        first = line[0]
        if DATE_SPAN.match(first["text"].strip()) and section in ("payments", "transactions"):
            self.row(pno, line, section)
            return
        if section == "transactions" and joined.startswith("Daily Cash Adjustment") and len(line) == 3:
            pct = int(PCT.match(line[1]["text"].strip()).group(1))
            adj = round(self.last_return * pct / 100)
            self.edit(pno, line[2], self.restyle(line[2]["text"], fmt(adj)))
            self.rows.append(self.model(self.rows[-1]["date"], "Daily Cash Adjustment", -adj,
                                        "charge" if adj > 0 else "payment", "transactions"))
            return
        if section == "transactions" and re.match(r"^\d+% Daily Cash at ", joined) and len(line) == 3:
            pct = joined.split("%")[0]
            self.edit(pno, line[0], f"{pct}% Daily Cash at FAKE STORE")
            self.edit(pno, line[2], self.fake_text(line[2]["text"]))
            return
        big = [s for s in line if MONEY_ONLY.match(s["text"]) and s["size"] >= 15]
        if big:
            for s in big:
                self.keyed.append((pno, s, "new" if s["bbox"][0] < 100 else "minimum"))
            for s in line:
                if s not in big:
                    self.scrub(pno, s)
            return
        key = None
        if joined.startswith("Total payments for this"):
            key = "payments"
        elif joined.startswith("Total charges, credits and returns"):
            key = "charges"
        elif joined.startswith("Total interest for this"):
            key = "interest"
        elif joined.startswith("Total Daily Cash this month") or joined.startswith("Daily Cash from") \
                or re.fullmatch(r"\$[\d,.]+ Total Daily Cash|Total Daily Cash \$[\d,.]+", joined):
            key = "dailycash"
        elif re.match(r"^\S{1,2} \$[\d,]+\.\d\d$", joined) and pno == 2 and first["bbox"][0] < 50:
            key = "interest"
        elif pno == 0:
            key = self.summary_key(line, joined)
        money = [s for s in line if MONEY_ONLY.match(s["text"])]
        if key and money:
            self.keyed.append((pno, money[-1], key))
            for s in line:
                if s is not money[-1]:
                    self.scrub(pno, s)
            return
        for s in line:
            if s in money:
                self.edit(pno, s, self.fake_text(s["text"]))
            else:
                self.scrub(pno, s)

    @staticmethod
    def summary_key(line, joined):
        for label, key in (("Previous Monthly Balance", "previous"), ("Previous Total Balance", "previous"),
                           ("Total Balance", "new")):
            if joined.startswith(label):
                return key
        return None

    def fake_text(self, text):
        return MONEY_ANY.sub(lambda m: self.fake_money(m.group(0)), text)

    def scrub(self, pno, span):
        text = span["text"]
        new = text
        if re.search(r"delozier|@", new, re.I):
            new = re.sub(r"Scott DeLozier, \S+@\S+", f"{FAKE_NAME}, {FAKE_EMAIL}", new)
        for m in re.finditer(r"ending in (\d{4})", new):
            self.bank_digits.add(m.group(1))
        new = re.sub(r"ending in \d{4}", "ending in 4242", new)
        mm = MONTHS_TEXT.match(text.strip())
        if mm:
            new = f"{self.rng.randint(12, 240)} {mm.group(2)}"
        elif WHOLE_DOLLARS.match(text):
            new = f"${self.rng.randint(100, 9999):,} "
        if new != text:
            self.edit(pno, span, new)

    def model(self, d, desc, amount, ttype, section):
        return {"date": d, "description": desc, "amount": amount, "transaction_type": ttype, "section": section}

    def row(self, pno, line, section):
        d = datetime.strptime(line[0]["text"].strip(), "%m/%d/%Y").date().isoformat()
        money = line[-1]
        if section == "payments":
            desc = re.sub(r"ending in \d{4}", "ending in 4242", line[1]["text"].strip())
            for m in re.finditer(r"ending in (\d{4})", line[1]["text"]):
                self.bank_digits.add(m.group(1))
            amount = self.rng.randint(2000, 90000)
            self.edit(pno, line[1], desc)
            self.edit(pno, money, self.restyle(money["text"], fmt(amount)))
            self.rows.append(self.model(d, desc, amount, "payment", "payments"))
            return
        desc = self.fake_desc()
        if len(line) == 5:
            pct = int(PCT.match(line[2]["text"].strip()).group(1))
            amount = self.rng.randint(150, 9500)
            self.edit(pno, line[1], desc)
            self.edit(pno, line[3], self.restyle(line[3]["text"], fmt(round(amount * pct / 100))))
            self.edit(pno, money, self.restyle(money["text"], fmt(amount)))
            self.rows.append(self.model(d, desc, -amount, "charge", "transactions"))
            self.rows[-1]["dc"] = round(amount * pct / 100)
        else:
            amount = self.rng.randint(300, 4000)
            desc = f"{desc} (RETURN)"
            self.edit(pno, line[1], desc)
            self.edit(pno, money, self.restyle(money["text"], fmt(amount)))
            self.rows.append(self.model(d, desc, amount, "payment", "transactions"))
            self.last_return = amount

    def finish(self):
        payments = sum(r["amount"] for r in self.rows if r["section"] == "payments")
        charges = sum(-r["amount"] for r in self.rows if r["section"] == "transactions")
        dailycash = sum(r.get("dc", 0) for r in self.rows)
        interest = 0
        interest_spans = [(p, s) for p, s, k in self.keyed if k == "interest"]
        for _, span in interest_spans:
            interest = cents(self.fake_money(MONEY_ANY.search(span["text"]).group(0)))
            break
        previous = self.rng.randint(payments + 5000, payments + 150000)
        new = previous - payments + charges + interest
        values = {
            "previous": previous, "new": new, "payments": -payments, "charges": charges,
            "interest": interest, "dailycash": dailycash,
            "minimum": min(new, 2500 + self.rng.randint(0, 3000)),
        }
        self.new_balance = new
        for pno, span, key in self.keyed:
            self.edit(pno, span, self.restyle(span["text"], fmt(values[key])))
        if interest:
            self.rows.append(self.model("end", "Interest Charged", -interest, "fee", "interest"))

    @staticmethod
    def restyle(original, number):
        return MONEY_ANY.sub(number, original, count=1)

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
                new = text.strip()
                if not new:
                    continue
                font = "hebo" if "Display" in span["font"] or "Rounded" in span["font"] else "helv"
                size = span["size"]
                width = pymupdf.get_text_length(new, fontname=font, fontsize=size)
                trailing = pymupdf.get_text_length(" ", fontname=font, fontsize=size) if span["text"].endswith(" ") else 0
                x = span["bbox"][2] - width - trailing if right else span["origin"][0]
                c = span["color"]
                color = ((c >> 16 & 255) / 255, (c >> 8 & 255) / 255, (c & 255) / 255)
                page.insert_text((x, span["origin"][1]), new, fontname=font, fontsize=size, color=color)


def squash(text):
    return "".join(text.split())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source", type=Path)
    ap.add_argument("dest", type=Path)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()

    parse(args.source.read_bytes())  # the source must be a statement the app already reconciles
    doc = pymupdf.open(args.source)
    fiction = Fictionalizer(doc, args.seed)
    fiction.collect()
    fiction.finish()
    fiction.apply()
    doc.save(args.dest, garbage=3, deflate=True)

    out = args.dest.read_bytes()
    rows, _, end_balance = parse(out)
    got = [(squash(r["raw_description"]), f"{r['amount']:.2f}", r["transaction_type"]) for r in rows]
    want = [(squash(r["description"]), f"{r['amount'] / 100:.2f}", r["transaction_type"]) for r in fiction.rows]
    if got != want:
        diffs = [(g, w) for g, w in zip(got, want) if g != w][:2]
        raise SystemExit(f"Fictional copy does not parse as modelled ({len(got)} vs {len(want)}): {diffs}")
    if abs(end_balance - fiction.new_balance / 100) > 0.005:
        raise SystemExit("Ending balance mismatch.")

    sensitive = ["DELOZIER", "SCOTTY", "GMAIL", *fiction.bank_digits]
    text = "".join(p.get_text() for p in pymupdf.open(args.dest))
    def large_amounts(t):
        return {m for m in re.findall(r"([\d,]+\.\d\d)(?! ?%)", t) if cents(m) >= 1000}

    shared = large_amounts("".join(p.get_text() for p in pymupdf.open(args.source))) & large_amounts(text)
    if shared:
        raise SystemExit(f"Leak check failed: {len(shared)} real amount(s) remain; try another --seed.")
    leaks = [s for s in sensitive if s.lower() in text.lower()]
    if leaks:
        raise SystemExit(f"Leak check failed: {len(leaks)} sensitive value(s) remain.")

    out_rows = []
    for r, parsed in zip(fiction.rows, rows):
        out_rows.append({"date": parsed["date"].isoformat(), "description": r["description"],
                         "amount": f"{r['amount'] / 100:.2f}", "transaction_type": r["transaction_type"]})
    with args.dest.with_suffix(".expected.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "description", "amount", "transaction_type"])
        w.writeheader()
        w.writerows(out_rows)
    print(f"{args.dest.name}: {len(rows)} rows, reconciles, leak check passed")


if __name__ == "__main__":
    main()
