"""Generate a fictional, visually busy three-page statement for parser tests."""

import re
import zlib


PAGE_TEXT = [
    [
        "ACCOUNT STATEMENT",
        "Fictional Community Credit Union",
        "123 Example Avenue",
        "Sampletown, ZZ 00000",
        "Statement For: 03/01/2025 - 03/31/2025",
        "Page 1 of 3    Account: XXXX0000",
        "EXAMPLE ACCOUNT HOLDER",
        "987 Imaginary Lane",
        "Sampletown, ZZ 00000",
        "Account Summary",
        "Customer service: 000-000-0000",
        "Fictional statement for parser testing",
        "Account balances as of 03/31/2025",
        "Primary Share $5.00",
        "Interest Checking $1,920.50",
        "Account Balance Total $1,925.50",
        "Total available balances $1,925.50",
        "Primary Share Beginning Balance $5.00-",
        "0 Total Deposits for $0.00-",
        "0 Total Withdrawals for $0.00-",
        "Ending Balance $5.00-",
        "Interest Checking Beginning Balance $1,000.00-",
        "Annual Percentage Yield Earned 0.01 percent",
        "4 Total Deposits for $1,500.50-",
        "14 Total Withdrawals for $580.00-",
        "Ending Balance $1,920.50-",
        "Interest Checking Transaction Detail",
        "Date Transaction Description Amount- Balance-",
        "03/01 Deposit ACH PAYROLL EXAMPLE $1,000.00- $2,000.00-",
        "03/02 Withdrawal CARD GROCERY SAMPLE $40.00- $1,960.00-",
        "03/03 Withdrawal ACH UTILITY SAMPLE $20.00- $1,940.00-",
        "03/04 Withdrawal CHECK SAMPLE 2001 $100.00- $1,840.00-",
        "03/05 Withdrawal CARD CAFE EXAMPLE $15.00- $1,825.00-",
        "03/06 Withdrawal CARD FUEL SAMPLE $25.00- $1,800.00-",
        "03/07 Withdrawal ACH INSURANCE SAMPLE $75.00- $1,725.00-",
        "03/08 Withdrawal CARD MARKET SAMPLE $50.00- $1,675.00-",
        "03/09 Withdrawal CARD PHARMACY SAMPLE $30.00- $1,645.00-",
        "03/10 Withdrawal ACH PHONE EXAMPLE $60.00- $1,585.00-",
        "03/11 Withdrawal CARD BOOKS SAMPLE $35.00- $1,550.00-",
        "03/12 Withdrawal CARD HARDWARE SAMPLE $45.00- $1,505.00-",
        "03/13 Deposit ACH REFUND EXAMPLE $200.00- $1,705.00-",
        "03/14 Withdrawal CARD PARKING SAMPLE $10.00- $1,695.00-",
        "03/15 Withdrawal CARD DINNER SAMPLE $55.00- $1,640.00-",
        "Continued on next page",
    ],
    [
        "ACCOUNT STATEMENT",
        "Fictional Community Credit Union",
        "123 Example Avenue",
        "Sampletown, ZZ 00000",
        "Statement For: 03/01/2025 - 03/31/2025",
        "Page 2 of 3    Account: XXXX0000",
        "Fictional statement for parser testing",
        "Interest Checking Transaction Detail Continued",
        "Date Transaction Description Amount- Balance-",
        "03/16 Withdrawal ACH INTERNET SAMPLE $20.00- $1,620.00-",
        "03/17 Deposit ACH TRANSFER EXAMPLE $300.00- $1,920.00-",
        "03/18 Dividend DIVIDEND EXAMPLE $0.50- $1,920.50-",
        "End of transaction detail",
    ],
    [
        "ACCOUNT STATEMENT",
        "Fictional Community Credit Union",
        "123 Example Avenue",
        "Sampletown, ZZ 00000",
        "Statement For: 03/01/2025 - 03/31/2025",
        "Page 3 of 3    Account: XXXX0000",
        "Checking Account Information",
        "Example information and service notices",
        "Activity summary                  Count                 Amount",
        "Deposits                             4              $1,500.50",
        "Withdrawals                         14                $580.00",
        "Fees                                 0                  $0.00",
        "Illustrative check register",
        "Number              Amount              Number              Amount",
        "2001               $100.00              2002                 $0.00",
        "Important example notices",
    ]
    + [f"Fictional informational notice line {i:02d}." for i in range(1, 60)],
]


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _page_stream(index: int, lines: list[str]) -> bytes:
    commands = ["q", "0.85 G", "0.5 w"]
    # Decorative shapes and a small fictional image exercise non-text objects.
    rectangle_counts = [39, 6, 19]
    line_counts = [71, 2, 93]
    for i in range(rectangle_counts[index]):
        commands.append(f"{20 + (i % 15) * 35} {25 + (i // 15) * 8} 28 3 re S")
    for i in range(line_counts[index]):
        y = 55 + i * 7
        commands.append(f"20 {y} m 590 {y} l S")
    if index == 2:
        for i in range(31):
            y = 60 + i * 15
            commands.append(f"25 {y} m 30 {y + 3} 35 {y + 3} 40 {y} c S")
    for i in range([3, 2, 4][index]):
        commands.append(f"q 8 0 0 8 {520 + i * 10} 760 cm /Im1 Do Q")
    commands.append("Q")
    header_index = next(
        (i for i, line in enumerate(lines) if line.startswith("Date Transaction ")),
        None,
    )
    for i, line in enumerate(lines):
        if header_index is None:
            top = 32 + i * 9
        elif i < header_index:
            top = (32 + i * 19) if index == 0 else (32 + i * 10)
        elif i == header_index:
            top = 556 if index == 0 else 124
        elif line.startswith(("Continued", "End of transaction")):
            top = 768
        else:
            top = (566 if index == 0 else 134) + (i - header_index - 1) * 12.3

        match = re.fullmatch(
            r"(\d{2}/\d{2}) (Deposit|Withdrawal|Dividend) (.+) (\$\S+) (\$\S+)",
            line,
        )
        if match:
            parts = zip([36, 65, 113, 465, 528], match.groups())
        else:
            parts = [(36, line)]
        for x, text in parts:
            commands.append(
                f"BT /F1 8 Tf {x} {792 - top - 8:.1f} Td ({_escape(text)}) Tj ET"
            )
    return "\n".join(commands).encode("ascii")


def make_statement_pdf() -> bytes:
    image = zlib.compress(bytes([200, 200, 200, 100, 150, 200] * 2))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [5 0 R 7 0 R 9 0 R] /Count 3 >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        (
            f"<< /Type /XObject /Subtype /Image /Width 2 /Height 2 "
            f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode "
            f"/Length {len(image)} >>\nstream\n"
        ).encode("ascii") + image + b"\nendstream",
    ]
    for index, lines in enumerate(PAGE_TEXT):
        content_id = 6 + index * 2
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 3 0 R >> /XObject << /Im1 4 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode("ascii")
        )
        stream = _page_stream(index, lines)
        objects.append(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"\nendstream"
        )

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, content in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode("ascii") + content + b"\nendobj\n")
    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(pdf)
