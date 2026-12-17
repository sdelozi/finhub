"""Make a private, layout-preserving fictional copy of a 1st MidAmerica statement.

Usage (from backend/):
    python tools/make_fictional_statement.py SOURCE.pdf DEST.pdf [--seed N]

Transaction descriptions, amounts, balances, summary totals, the mailing name and
address, and member/account digits are replaced with fake values that still
reconcile. Graphics, images, page structure and disclosure text are retained, so
the output is PRIVATE: keep it in a git-ignored folder. A sibling
DEST.expected.csv holds the fictional rows from the generator's own model.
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

MONEY_FULL = re.compile(r"^(\$?)([\d,]+\.\d{2})(-?)$")
MONEY_TOKEN = re.compile(r"\$?\d[\d,]*\.\d{2}(?!\d)")
LONG_DIGITS = re.compile(r"\d{5,}")
DATE = re.compile(r"^\d{2}/\d{2}$")
TYPE = re.compile(r"^(Deposit|Withdrawal|Dividend)\b\s*(.*)$", re.S)
PERIOD = re.compile(r"(\d{2}/\d{2}/\d{4})\s*-\s*(\d{2}/\d{2}/\d{4})")
SECTION_NAME = re.compile(r"CHECKING|SHARE")

DESCRIPTIONS = {
    "Deposit": [
        "ACH PAYROLL EXAMPLE EMPLOYER", "MOBILE CHECK DEPOSIT SAMPLE",
        "ONLINE TRANSFER FROM FAKE ACCT", "ACH REFUND FAKE RETAILER",
    ],
    "Withdrawal": [
        "POS DEBIT SAMPLE GROCERY", "ACH WITHDRAWAL FAKE UTILITY CO",
        "DEBIT CARD FAKE RESTAURANT", "ONLINE TRANSFER TO FAKE ACCT",
        "ACH PAYMENT FAKE CARD SERVICES", "POS DEBIT FICTIONAL GAS STATION",
    ],
}
FILLER = ["ALPHA", "BRAVO", "DELTA", "OMEGA", "SIGMA", "NORTH", "RIVER"]
SUBLINES = ["MEMO: FAKE NOTE", "REF: SAMPLE REFERENCE", "NOTE: FICTIONAL DETAIL"]
FAKE_ADDRESS = ["JANE Q SAMPLE", "123 FAKE STREET", "SPRINGFIELD IL 62701-0000"]


def is_bold(span):
    return bool(span["flags"] & 16) or span["font"].endswith("B")


def clusters(spans):
    out = []
    for span in sorted(spans, key=lambda s: (s["bbox"][1], s["bbox"][0])):
        if out and abs(span["bbox"][1] - out[-1][0]) <= 3.5:
            out[-1][1].append(span)
        else:
            out.append((span["bbox"][1], [span]))
    return [sorted(line, key=lambda s: s["bbox"][0]) for _, line in out]


class Fictionalizer:
    def __init__(self, doc, seed):
        self.doc = doc
        self.rng = random.Random(seed)
        digits = list(range(10))
        while True:
            self.rng.shuffle(digits)
            if all(i != d for i, d in enumerate(digits)):
                break
        self.digit_map = {str(i): str(d) for i, d in enumerate(digits)}
        self.pages = []
        self.edits = {}
        self.used = set()
        self.sections = []
        self.originals = {"text": [], "money": []}

    def map_digits(self, text):
        return re.sub(r"\d", lambda m: self.digit_map[m.group()], text)

    def edit(self, page, span, text, align="left"):
        self.edits.setdefault(page, []).append((span, text, align))
        self.used.add(id(span))

    def money_edit(self, page, span, value):
        prefix, number, suffix = MONEY_FULL.match(span["text"].strip()).groups()
        self.originals["money"].append(number)
        self.edit(page, span, f"{prefix}{value:,.2f}{suffix}", "right")

    def collect(self):
        for page in self.doc:
            spans = [
                s for b in page.get_text("dict")["blocks"]
                for line in b.get("lines", []) for s in line["spans"]
                if s["text"].strip()
            ]
            self.pages.append((spans, clusters(spans)))

    def find_sections(self):
        last_heading = ""
        for pi, (_, lines) in enumerate(self.pages):
            previous_row = None
            for line in lines:
                for span in line:
                    if is_bold(span) and SECTION_NAME.search(span["text"].upper()) and span["bbox"][0] < 300:
                        last_heading = span["text"].upper()
                texts = [s["text"].strip() for s in line]

                def label(name):
                    return next(
                        (s for s in line
                         if re.fullmatch(rf"(?:\d+\s+)?{name}", s["text"].strip())
                         and s["bbox"][0] > 350),
                        None,
                    )

                beginning = label("Beginning Balance")
                if beginning:
                    self.sections.append({
                        "kind": "checking" if "CHECKING" in last_heading else "other",
                        "begin": (pi, line, beginning), "dep": None, "wd": None,
                        "end": None, "rows": [], "in_summary": True,
                    })
                    previous_row = None
                    continue
                if not self.sections:
                    continue
                section = self.sections[-1]
                if texts[0] == "Date" and any(t.startswith("Transaction") for t in texts):
                    section["in_summary"] = False
                    previous_row = None
                    continue
                if section["in_summary"]:
                    for name, key in (
                        ("Total Deposits for", "dep"),
                        ("Total Withdrawals for", "wd"),
                        ("Ending Balance", "end"),
                    ):
                        found = label(name)
                        if found and section[key] is None:
                            section[key] = (pi, line, found)
                    continue
                if DATE.match(texts[0]) and len(line) > 2 and TYPE.match(texts[1]):
                    money = [s for s in line[2:] if MONEY_FULL.match(s["text"].strip())]
                    if len(money) != 2:
                        raise SystemExit("Unsupported layout: transaction row amounts.")
                    desc = [s for s in line[1:] if s["bbox"][0] < money[0]["bbox"][0] - 1]
                    row = {"page": pi, "date": line[0], "desc": desc, "money": money, "sub": None}
                    section["rows"].append(row)
                    previous_row = row
                    continue
                if (
                    previous_row and not DATE.match(texts[0])
                    and abs(line[0]["bbox"][0] - previous_row["desc"][0]["bbox"][0]) < 3
                    and not any(MONEY_FULL.match(t) for t in texts)
                ):
                    previous_row["sub"] = line
                previous_row = None

    def fake_amount(self, original):
        digits = len(str(int(original)))
        low = 10 ** (digits - 1) if digits > 1 else 0
        while True:
            value = Decimal(self.rng.randint(low, 10 ** digits - 1)) + Decimal(
                self.rng.randint(0, 99)
            ) / 100
            if value > 0 and f"{value:,.2f}" not in self.originals["money"]:
                return value

    def fit(self, text, length):
        if len(text) > length:
            text = text[:length].rsplit(" ", 1)[0] if " " in text[:length] else text[:length]
        while len(text) < length - 3:
            text += " " + self.rng.choice(FILLER)
        return text[:max(length, 1)].strip()

    def fictionalize_sections(self):
        for section in self.sections:
            rows = section["rows"]
            total = Decimal(0)
            lowest = Decimal(0)
            for row in rows:
                kind, rest = TYPE.match(row["desc"][0]["text"].strip()).groups()
                for extra in row["desc"][1:]:
                    rest += " " + extra["text"].strip()
                rest = " ".join(rest.split())
                amount_span = row["money"][0]
                original = Decimal(
                    MONEY_FULL.match(amount_span["text"].strip()).group(2).replace(",", "")
                )
                row["kind"] = kind
                row["original_description"] = rest
                if kind == "Dividend":
                    row["description"] = rest
                else:
                    row["description"] = self.fit(self.rng.choice(DESCRIPTIONS[kind]), len(rest))
                self.originals["text"].append((kind, rest))
                row["amount"] = self.fake_amount(original)
                total += row["amount"] if kind != "Withdrawal" else -row["amount"]
                lowest = min(lowest, total)
            opening = -lowest + Decimal(self.rng.randint(500, 20000)) + Decimal(
                self.rng.randint(1, 99)
            ) / 100
            balance = opening
            deposits = [r for r in rows if r["kind"] != "Withdrawal"]
            withdrawals = [r for r in rows if r["kind"] == "Withdrawal"]
            for row in rows:
                balance += row["amount"] if row["kind"] != "Withdrawal" else -row["amount"]
                row["balance"] = balance
            section["opening"] = opening
            section["deposit_total"] = sum((r["amount"] for r in deposits), Decimal(0))
            section["withdrawal_total"] = sum((r["amount"] for r in withdrawals), Decimal(0))
            section["closing"] = balance
            section["deposit_count"] = len(deposits)
            section["withdrawal_count"] = len(withdrawals)

    def plan_section_edits(self):
        for section in self.sections:
            for key, value in (
                ("begin", section["opening"]),
                ("dep", section["deposit_total"]),
                ("wd", section["withdrawal_total"]),
                ("end", section["closing"]),
            ):
                if section[key] is None:
                    raise SystemExit("Unsupported layout: incomplete account summary.")
                page, line, label = section[key]
                money = next(
                    (s for s in line
                     if s["bbox"][0] >= label["bbox"][2] - 1 and MONEY_FULL.match(s["text"].strip())),
                    None,
                )
                if money is None:
                    raise SystemExit("Unsupported layout: summary amount not found.")
                self.money_edit(page, money, value)
                if key in ("dep", "wd"):
                    count = section["deposit_count" if key == "dep" else "withdrawal_count"]
                    inline = re.match(r"^(\d+)(\s+Total.*)$", label["text"].strip())
                    if inline:
                        self.edit(page, label, f"{count}{inline.group(2)}")
                        continue
                    count_span = next(
                        (s for s in reversed(line)
                         if s["text"].strip().isdigit() and s["bbox"][2] <= label["bbox"][0] + 1),
                        None,
                    )
                    if count_span is None:
                        raise SystemExit("Unsupported layout: summary count not found.")
                    self.edit(page, count_span, str(count), "right")
            for row in section["rows"]:
                page = row["page"]
                first = row["desc"][0]
                self.edit(page, first, f"{row['kind']} {row['description']}".strip(), "left")
                for extra in row["desc"][1:]:
                    self.edit(page, extra, "")
                self.money_edit(page, row["money"][0], row["amount"])
                self.money_edit(page, row["money"][1], row["balance"])
                if row["sub"]:
                    original = " ".join(s["text"].strip() for s in row["sub"])
                    self.originals["text"].append(("sub", original))
                    self.edit(page, row["sub"][0], self.fit(self.rng.choice(SUBLINES), len(original)))
                    for extra in row["sub"][1:]:
                        self.edit(page, extra, "")

    def name_tokens(self):
        tokens = set()
        for spans, _ in self.pages[:2]:
            for span in spans:
                match = re.match(r"\s*Joint Owner:\s*(.+)", span["text"])
                if match:
                    tokens.update(re.findall(r"[A-Za-z]{3,}", match.group(1)))
        for span in self.pages[0][0]:
            if span["font"] == "Helvetica" and abs(span["bbox"][0] - 72) < 2 \
                    and 155 < span["bbox"][1] < 168:
                tokens.update(re.findall(r"[A-Za-z]{3,}", span["text"]))
        return tokens

    def scrub_names(self, text):
        for token in self.names:
            text = re.sub(rf"\b{re.escape(token)}\b", "SAMPLE", text, flags=re.I)
        return text

    def plan_generic_edits(self):
        self.names = self.name_tokens()
        for pi, (spans, _) in enumerate(self.pages):
            if pi > 1:
                continue
            if pi == 0:
                address = sorted(
                    (s for s in spans if s["font"] == "Helvetica" and abs(s["size"] - 9) < 0.1
                     and abs(s["bbox"][0] - 72) < 2 and 150 < s["bbox"][1] < 200),
                    key=lambda s: s["bbox"][1],
                )
                if len(address) != len(FAKE_ADDRESS):
                    raise SystemExit("Unsupported layout: mailing block not found.")
                for span, text in zip(address, FAKE_ADDRESS):
                    self.originals["text"].append(("address", span["text"].strip()))
                    self.edit(pi, span, text)
            for span in spans:
                if id(span) in self.used:
                    continue
                text = span["text"]
                new = self.scrub_names(text)
                if new != text:
                    self.originals["text"].append(("name", text.strip()))
                if is_bold(span) and span["size"] >= 9.5 and span["bbox"][0] < 300 \
                        and SECTION_NAME.search(text):
                    new = re.sub(r"(CHECKING|SHARE)\s+ID\s*(\d+)", r"\1ID\2", self.map_digits(text))
                else:
                    new = MONEY_TOKEN.sub(lambda m: self.map_digits(m.group()), new)
                    if not (span["bbox"][0] < 300 and span["bbox"][1] < 90):
                        new = LONG_DIGITS.sub(lambda m: self.map_digits(m.group()), new)
                        for run in LONG_DIGITS.findall(text):
                            self.originals["text"].append(("digits", run))
                    for token in MONEY_TOKEN.findall(text):
                        self.originals["money"].append(token.lstrip("$"))
                if new != text:
                    self.edit(pi, span, new)

    def apply(self):
        for pi, page in enumerate(self.doc):
            edits = self.edits.get(pi, [])
            for span, _, _ in edits:
                x0, y0, x1, y1 = span["bbox"]
                page.add_redact_annot(
                    pymupdf.Rect(x0 + 0.6, y0 + 1, x1 - 0.6, y1 - 1), fill=False, cross_out=False
                )
            if edits:
                page.apply_redactions(
                    images=pymupdf.PDF_REDACT_IMAGE_NONE,
                    graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                )
            for span, text, align in edits:
                if not text:
                    continue
                font = "hebo" if is_bold(span) else "helv"
                size = span["size"]
                width = pymupdf.get_text_length(text, fontname=font, fontsize=size)
                limit = max(span["bbox"][2] - span["bbox"][0], 1) * (1.0 if align == "right" else 1.15)
                if width > limit:
                    size = max(size * limit / width, size * 0.7)
                    width = pymupdf.get_text_length(text, fontname=font, fontsize=size)
                x = span["bbox"][2] - width if align == "right" else span["origin"][0]
                color = tuple(((span["color"] >> shift) & 255) / 255 for shift in (16, 8, 0))
                page.insert_text(
                    (x, span["origin"][1]), text, fontname=font, fontsize=size, color=color
                )

    def checking(self):
        sections = [s for s in self.sections if s["kind"] == "checking"]
        if len(sections) != 1:
            raise SystemExit("Unsupported layout: expected exactly one checking section.")
        return sections[0]

    def period(self):
        for span in self.pages[0][0]:
            match = PERIOD.search(span["text"])
            if match:
                return tuple(datetime.strptime(g, "%m/%d/%Y").date() for g in match.groups())
        raise SystemExit("Statement period not found.")

    def expected_rows(self):
        start, end = self.period()
        rows = []
        for row in self.checking()["rows"]:
            month, day = map(int, row["date"]["text"].strip().split("/"))
            date = next(
                datetime(year, month, day).date()
                for year in (start.year, end.year)
                if start <= datetime(year, month, day).date() <= end
            )
            signed = -row["amount"] if row["kind"] == "Withdrawal" else row["amount"]
            rows.append({
                "date": date.isoformat(),
                "description": " ".join(row["description"].split()),
                "amount": f"{signed:.2f}",
                "transaction_type": "charge" if row["kind"] == "Withdrawal" else "deposit",
            })
        return rows


def verify(fiction, dest):
    from parsers.first_midamerica import parse

    parsed = parse(dest.read_bytes(), is_pdf=True)[0]
    expected = fiction.expected_rows()
    squash = lambda s: "".join(s.split())
    got = [
        {
            "date": r["date"].isoformat(),
            "description": " ".join(r["raw_description"].split()),
            "amount": f"{r['amount']:.2f}",
            "transaction_type": r["transaction_type"],
        }
        for r in parsed
    ]
    if [{**r, "description": squash(r["description"])} for r in got] != [
        {**r, "description": squash(r["description"])} for r in expected
    ]:
        diffs = [(g, e) for g, e in zip(got, expected) if g != e][:2]
        raise SystemExit(
            f"Parser output does not match the fictional model "
            f"({len(got)} vs {len(expected)} rows); first diffs: {diffs}"
        )
    text = "\n".join(page.get_text() for page in pymupdf.open(dest))
    flat = " ".join(text.split())
    leaks = 0
    for kind, value in fiction.originals["text"]:
        if kind == "Dividend" or len(value) < 6:
            continue
        if " ".join(value.split()) in flat:
            leaks += 1
            print("leak kind:", kind, "length:", len(value))
    for number in {n for n in fiction.originals["money"] if len(n) >= 5}:
        if re.search(rf"(?<![\d.,]){re.escape(number)}(?!\d)", text):
            leaks += 1
            print("leak kind: money, length:", len(number))
    if leaks:
        raise SystemExit(f"Leak check failed: {leaks} original value(s) remain.")
    return len(expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()

    doc = pymupdf.open(args.source)
    fiction = Fictionalizer(doc, args.seed)
    fiction.collect()
    fiction.find_sections()
    fiction.fictionalize_sections()
    fiction.plan_section_edits()
    fiction.plan_generic_edits()
    fiction.apply()
    doc.set_metadata({})
    doc.del_xml_metadata()
    doc.save(args.dest, garbage=3, deflate=True)
    count = verify(fiction, args.dest)

    expected = args.dest.with_suffix(".expected.csv")
    with expected.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file, fieldnames=["date", "description", "amount", "transaction_type"]
        )
        writer.writeheader()
        writer.writerows(fiction.expected_rows())
    print(f"{args.dest.name}: {count} checking rows, parser and leak checks passed")


if __name__ == "__main__":
    main()
