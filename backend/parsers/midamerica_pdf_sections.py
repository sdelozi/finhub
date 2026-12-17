"""Identify the supported checking summary and transaction-table pages."""

import re
from dataclasses import dataclass

from parsers.midamerica_reconciliation import StatementSummary
from parsers.midamerica_summary import extract_checking_summary


_HEADER = "Date Transaction Description Amount- Balance-"
_CHECKING_SUMMARY = re.compile(r"^(.*?)\bBeginning Balance\b", re.IGNORECASE)
_ACCOUNT_SECTION = re.compile(
    r"\b(?:checking|savings|share)(?:[A-Z]{1,3}\d+)?\b.*\b(?:transaction detail|continued)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CheckingTable:
    summary: StatementSummary
    heading_lines: tuple[tuple[int, int], ...]


def select_checking_table(page_texts: list[str]) -> CheckingTable:
    """Reject tables that cannot be associated with one checking summary.

    The first table must be on the summary page after that summary and have
    either a matching label or an immediately following labelled continuation.
    Page and line offsets are zero-based.
    """
    pages = [text.splitlines() for text in page_texts]
    candidates = []
    headings = []
    for page_index, lines in enumerate(pages):
        for line_index, line in enumerate(lines):
            match = _CHECKING_SUMMARY.search(line)
            if match and re.search(r"\bChecking(?:[A-Z]{1,3}\d+)?\s*$", match.group(1), re.IGNORECASE):
                candidates.append((page_index, line_index, match.group(1).strip()))
            if _HEADER in line:
                headings.append((page_index, line_index))
    if not headings:
        raise ValueError("Could not find a supported transaction table heading in PDF.")
    summary = extract_checking_summary("\n".join(page_texts))
    if len(candidates) != 1:
        raise ValueError("Missing or ambiguous checking account summary in PDF.")

    summary_page, summary_line, label = candidates[0]
    # Tables of other accounts (e.g. a share account listed first) precede the checking summary.
    headings = [h for h in headings if h > (summary_page, summary_line)]
    if not headings:
        raise ValueError("Could not find a supported transaction table heading in PDF.")
    account_detail = re.compile(
        rf"^\s*{re.escape(label)}\s+Transaction Detail\b", re.IGNORECASE
    )
    account_continuation = re.compile(
        rf"^\s*{re.escape(label)}\s+(?:Transaction Detail\s+)?Continued\b",
        re.IGNORECASE,
    )
    first_page, first_line = headings[0]
    if first_page != summary_page or first_line <= summary_line:
        raise ValueError("Cannot associate the checking summary with a transaction table in PDF.")
    between = pages[summary_page][summary_line + 1:first_line]
    if any(re.search(r"\bBeginning Balance\b", line, re.IGNORECASE) for line in between):
        raise ValueError("Cannot associate the checking summary with a transaction table in PDF.")
    for line in between:
        if _ACCOUNT_SECTION.search(line) and not account_detail.match(line):
            raise ValueError("Ambiguous transaction account section in PDF.")
    if not any(account_detail.match(line) for line in between) and len(headings) < 2:
        raise ValueError("Cannot associate the checking summary with a transaction table in PDF.")

    previous_page = first_page
    for page_index, line_index in headings[1:]:
        if page_index != previous_page + 1:
            raise ValueError("Ambiguous transaction table continuation in PDF.")
        prefix = pages[page_index][:line_index]
        if not any(account_continuation.match(line) for line in prefix):
            raise ValueError("Ambiguous transaction table continuation in PDF.")
        if any(
            _ACCOUNT_SECTION.search(line) and not account_continuation.match(line)
            for line in prefix
        ):
            raise ValueError("Ambiguous transaction account section in PDF.")
        previous_page = page_index
    for page_index in range(first_page, len(pages)):
        start = first_line + 1 if page_index == first_page else 0
        for line in pages[page_index][start:]:
            if re.search(r"\bBeginning Balance\b", line, re.IGNORECASE):
                raise ValueError("Ambiguous account section after transaction table in PDF.")
            if _ACCOUNT_SECTION.search(line) and not (
                account_detail.match(line) or account_continuation.match(line)
            ):
                raise ValueError("Ambiguous transaction account section in PDF.")
    return CheckingTable(summary, tuple(headings))
