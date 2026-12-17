"""Make a private, layout-preserving fictional copy of a Capital One Savor statement.

Usage (from backend/):
    python tools/make_fictional_capital_one.py SOURCE.pdf DEST.pdf [--seed N]

Merchant descriptions, amounts, balances, totals, name, address and card digits
are replaced with fake values that still reconcile. Graphics, images, page
structure and disclosure text are retained, so the output is PRIVATE: keep it in
a git-ignored folder. DEST.expected.csv holds the generator's own model rows.
"""

from __future__ import annotations

import argparse
import csv
import random
import re
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pymupdf  # noqa: E402

from parsers.capital_one_pdf import MONTHS, parse  # noqa: E402

MONEY_ONLY = re.compile(r"^[-+= ]*\$?\s*([\d,]+\.\d\d)\s*$")
MONEY_ANY = re.compile(r"[\d,]+\.\d\d")
DATE_SPAN = re.compile(r"^([A-Z][a-z]{2}) (\d{1,2})\s*$")
WHOLE_DOLLARS = re.compile(r"^\s*\$([\d,]+)\s*$")
PAY_WORDS = re.compile(r"PYMT|PAYMENT", re.I)

MERCHANTS = [
    "FAKE GROCER", "SAMPLE DINER", "EXAMPLE FUEL", "FICTIONAL PHARMACY", "TEST HARDWARE",
    "DEMO COFFEE", "MOCK BOOKSTORE", "SAMPLE STREAMING", "FAKE PIZZA", "EXAMPLE MARKET",
]
CITIES = ["SPRINGFIELD IL", "SHELBYVILLE IL", "RIVERTON IL", "LAKESIDE IL"]
FAKE_NAME, FAKE_STREET, FAKE_CITY = "JANE Q SAMPLE", "123 FAKE STREET", "SPRINGFIELD, IL 62701-0000"
FAKE_LAST4 = "4242"


def cents(value: str) -> int:
    return int((Decimal(value.replace(",", "")) * 100).to_integral_value())


def fmt(c: int) -> str:
    return f"{c / 100:,.2f}"


class Fictionalizer:
    def __init__(self, doc, seed):
        self.doc = doc
        self.rng = random.Random(seed)
        self.valmap: dict[str, str] = {}
        self.edits = []  # (page, span, new_text, right_anchor)
        self.rows = []  # model rows
        self.originals = set()
        self.last4 = None
        self.totals = []  # (page, span, key)
        self.summary = []  # (page, span, key)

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
        return f"{self.rng.choice(MERCHANTS)} #{self.rng.randint(100, 999)} {self.rng.choice(CITIES)}"

    def collect(self):
        text = "".join(p.get_text() for p in self.doc)
        m = re.search(r"ending in (\d{4})", text)
        self.last4 = m.group(1) if m else None
        period = re.search(r"([A-Z][a-z]{2}) (\d+), (\d{4}) - ([A-Z][a-z]{2}) (\d+), (\d{4})", text)
        self.start = date(int(period.group(3)), MONTHS[period.group(1)], int(period.group(2)))
        self.end = date(int(period.group(6)), MONTHS[period.group(4)], int(period.group(5)))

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
                if pno >= 2:
                    if "Payments, Credits and Adjustments" in joined:
                        section = "credits"
                    elif re.search(r"#\d+: Transactions$", joined) or joined.startswith("Transactions (Continued)"):
                        section = "transactions"
                    elif joined == "Fees":
                        section = "fees"
                    elif joined == "Interest Charged":
                        section = "interest"
                    elif joined.startswith("Totals Year-to-Date"):
                        section = "ytd"
                self.handle_line(pno, line, joined, section)

    def handle_line(self, pno, line, joined, section):
        first = line[0]
        money = [s for s in line if MONEY_ONLY.match(s["text"])]
        if pno >= 2 and len(line) >= 4 and DATE_SPAN.match(first["text"]) and DATE_SPAN.match(line[1]["text"]) \
                and section in ("credits", "transactions", "fees") and money:
            self.row(pno, line, section, money[-1])
            return
        if pno >= 2 and section in ("credits", "transactions", "fees") and abs(first["bbox"][0] - 164) < 3 \
                and not money and not DATE_SPAN.match(first["text"]) and not joined.startswith("Trans"):
            self.edit(pno, first, "FAKE DETAIL", False)
            return
        if pno >= 2 and money:
            key = None
            if re.search(r"#\d+: Total Transactions", joined) or "Total Transactions for This Period" in joined:
                key = "txn"
            elif "Total Fees for This Period" in joined:
                key = "fees"
            elif "Total Interest for This Period" in joined:
                key = "interest"
            elif section == "interest" and joined.startswith("Interest Charge on"):
                key = "interest_row"
            elif "Total Payments" in joined or "Total Credits" in joined:
                raise SystemExit("Unsupported layout: credits total line present.")
            if key:
                self.totals.append((pno, money[-1], key))
                for s in line:
                    if s is not money[-1]:
                        self.scrub(pno, s)
                return
        if pno == 0:
            for s in money:
                key = self.summary_key(line, s, pno)
                if key:
                    self.summary.append((pno, s, key))
                else:
                    self.edit(pno, s, self.fake_text(s["text"]), True)
            others = [s for s in line if s not in money]
            for s in others:
                self.scrub(pno, s)
            return
        for s in line:
            if s in money:
                self.edit(pno, s, self.fake_text(s["text"]), True)
            else:
                self.scrub(pno, s)

    def summary_key(self, line, span, pno):
        page_spans = self.page_spans(pno)
        label = ""
        cands = [
            s for s in page_spans
            if s is not span and s["text"].strip() not in {"+", "-", "=", "$"}
            and abs(s["bbox"][1] - span["bbox"][1]) <= 3 and s["bbox"][2] <= span["bbox"][0] + 1
            and s["bbox"][0] >= 300
        ]
        if cands:
            label = max(cands, key=lambda s: s["bbox"][2])["text"].strip()
        else:
            above = [
                s for s in page_spans
                if 0 < span["bbox"][1] - s["bbox"][1] < 16 and abs(s["bbox"][0] - span["bbox"][0]) < 5
            ]
            if above:
                label = max(above, key=lambda s: s["bbox"][1])["text"].strip()
        table = {
            "Previous Balance": "previous", "Payments": "payments", "Other Credits": "other",
            "Transactions": "txn", "Cash Advances": "cash", "Fees Charged": "fees",
            "Interest Charged": "interest", "New Balance": "new", "Credit Limit": "limit",
            "Minimum Payment Due": "minimum",
        }
        if label.startswith("Available Credit (as of"):
            return "available"
        return table.get(label)

    def page_spans(self, pno):
        if not hasattr(self, "_ps"):
            self._ps = {}
        if pno not in self._ps:
            self._ps[pno] = [
                s for b in self.doc[pno].get_text("dict")["blocks"] for l in b.get("lines", [])
                for s in l["spans"] if s["text"].strip()
            ]
        return self._ps[pno]

    def fake_text(self, text):
        return MONEY_ANY.sub(lambda m: self.fake_money(m.group(0)), text)

    def scrub(self, pno, span):
        text = span["text"]
        new = text
        for real, fake in (
            ("SCOTT R DELOZIER", FAKE_NAME), ("Scott R Delozier", FAKE_NAME.title()),
            ("ASHLAND AVE", "FAKE STREET"),
        ):
            new = new.replace(real, fake)
        new = re.sub(r"\b\d{3} FAKE STREET", FAKE_STREET, new)
        if re.search(r"GRANITE CITY", new):
            new = FAKE_CITY + " "
        if self.last4:
            new = new.replace(self.last4, FAKE_LAST4)
        if "POSTNET" in span["font"]:
            new = "".join(self.rng.choice("FDAT") for _ in text.strip()) + " "
        elif "OCRB" in span["font"]:
            new = re.sub(r"\d", lambda _: str(self.rng.randint(0, 9)), new)
        elif WHOLE_DOLLARS.match(text):
            new = f" ${self.rng.randint(100, 9999):,} "
        if new != text:
            self.edit(pno, span, new, False)

    def edit(self, pno, span, text, right):
        self.edits.append((pno, span, text, right))

    def row(self, pno, line, section, money_span):
        orig_desc = " ".join(s["text"].strip() for s in line[2:] if s is not money_span)
        credit = "-" in money_span["text"]
        keep = section == "fees" or (credit and PAY_WORDS.search(orig_desc))
        desc = orig_desc if keep else self.fake_desc()
        if section == "fees":
            amount = cents(self.fake_money(MONEY_ONLY.match(money_span["text"]).group(1)))
        elif credit:
            amount = self.rng.randint(2000, 90000) if PAY_WORDS.search(orig_desc) else self.rng.randint(300, 4000)
        else:
            amount = self.rng.randint(150, 9500)
        for s in line[2:]:
            if s is not money_span:
                self.edit(pno, s, desc if s is line[2] else "", False)
        sign = "- " if credit else ""
        self.edit(pno, money_span, f"{sign}${fmt(amount)}", True)
        t_month, t_day = line[0]["text"].split()
        month = MONTHS[t_month]
        year = self.end.year if month <= self.end.month else self.start.year
        self.rows.append({
            "date": date(year, month, int(t_day)).isoformat(), "description": desc,
            "amount": amount if credit else -amount,
            "transaction_type": "fee" if section == "fees" else ("payment" if credit else "charge"),
            "payment": bool(credit and PAY_WORDS.search(orig_desc)), "section": section,
        })

    def finish(self):
        txn = sum(-r["amount"] for r in self.rows if r["section"] == "transactions")
        fees = sum(-r["amount"] for r in self.rows if r["section"] == "fees")
        payments = sum(r["amount"] for r in self.rows if r["section"] == "credits" and r["payment"])
        other = sum(r["amount"] for r in self.rows if r["section"] == "credits" and not r["payment"])
        interest = 0
        for pno, span, key in self.totals:
            if key == "interest_row":
                orig = MONEY_ANY.search(span["text"]).group(0)
                value = cents(self.fake_money(orig))
                interest += value
                self.edit(pno, span, self.restyle(span["text"], fmt(value)), True)
        previous = self.rng.randint(payments + other + 5000, payments + other + 150000)
        new = previous - payments - other + txn + fees + interest
        limit = cents(self.fake_money(next(
            MONEY_ANY.search(s["text"]).group(0) for _, s, k in self.summary if k == "limit")))
        values = {
            "previous": previous, "payments": payments, "other": other, "txn": txn, "cash": 0,
            "fees": fees, "interest": interest, "new": new, "limit": limit, "available": limit - new,
        }
        self.new_balance = new
        if interest:
            self.rows.append({"date": self.end.isoformat(), "description": "Interest Charged", "amount": -interest,
                              "transaction_type": "fee", "payment": False, "section": "interest"})
        for pno, span, key in self.totals:
            if key != "interest_row":
                self.edit(pno, span, self.restyle(span["text"], fmt(values[key])), True)
        minimum = min(new, 2500 + self.rng.randint(0, 3000)) if new > 0 else 0
        for pno, span, key in self.summary:
            if key == "minimum":
                value = minimum
            elif key == "cash":
                if cents(MONEY_ANY.search(span["text"]).group(0)) != 0:
                    raise SystemExit("Unsupported layout: nonzero cash advances.")
                value = 0
            else:
                value = values[key]
            self.edit(pno, span, self.restyle(span["text"], fmt(value)), True)
        if new < 0:
            raise SystemExit("Fictional balance went negative; try another --seed.")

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
                font = "hebo" if "Bold2Bold" in span["font"] or span["size"] >= 12 else "helv"
                size = span["size"]
                width = pymupdf.get_text_length(new, fontname=font, fontsize=size)
                if "POSTNET" in span["font"]:
                    size = size * (span["bbox"][2] - span["bbox"][0]) / width
                    width = span["bbox"][2] - span["bbox"][0]
                x = span["bbox"][2] - width - 2 if right else span["origin"][0]
                c = span["color"]
                color = ((c >> 16 & 255) / 255, (c >> 8 & 255) / 255, (c & 255) / 255)
                page.insert_text((x, span["origin"][1]), new, fontname=font, fontsize=size, color=color)

    def expected_rows(self):
        return [
            {"date": r["date"], "description": r["description"], "amount": f"{r['amount'] / 100:.2f}",
             "transaction_type": r["transaction_type"]}
            for r in self.rows
        ]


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
    want = [(squash(r["description"]), r["amount"], r["transaction_type"]) for r in fiction.expected_rows()]
    if got != want:
        diffs = [(g, w) for g, w in zip(got, want) if g != w][:2]
        raise SystemExit(f"Fictional copy does not parse as modelled ({len(got)} vs {len(want)}): {diffs}")
    if abs(end_balance - fiction.new_balance / 100) > 0.005:
        raise SystemExit("Ending balance mismatch.")

    sensitive = ["DELOZIER", "ASHLAND", "GRANITE CITY"]
    if fiction.last4:
        sensitive.append(fiction.last4)
    text = "".join(p.get_text() for p in pymupdf.open(args.dest))
    leaks = [s for s in sensitive if s.lower() in text.lower()]
    if leaks:
        raise SystemExit(f"Leak check failed: {len(leaks)} sensitive value(s) remain.")

    with args.dest.with_suffix(".expected.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "description", "amount", "transaction_type"])
        w.writeheader()
        w.writerows(fiction.expected_rows())
    print(f"{args.dest.name}: {len(rows)} rows, reconciles, leak check passed")


if __name__ == "__main__":
    main()
