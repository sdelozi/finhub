"""Account-table association for synthetic statements."""

import pytest

from parsers.midamerica_pdf_sections import select_checking_table


SUMMARY = (
    "Interest Checking Beginning Balance $100.00-\n"
    "1Total Deposits for $10.00-\n"
    "0 Total Withdrawals for $0.00-\n"
    "Ending Balance $110.00-\n"
)
HEADING = "Date Transaction Description Amount- Balance-"
FIRST = SUMMARY + "Interest Checking Transaction Detail\n" + HEADING
CONTINUED = "Interest Checking Transaction Detail Continued\n" + HEADING


def test_summary_and_continuation_are_associated():
    selection = select_checking_table([FIRST, CONTINUED, "Information page"])
    assert selection.heading_lines == ((0, 5), (1, 1))
    assert selection.summary.deposit_count == 1


def test_other_account_table_and_id_suffixed_label_before_checking_are_supported():
    share = "Basic Share ID0001 Beginning Balance $5.00-\n" + HEADING + "\n"
    summary = SUMMARY.replace("Interest Checking", "Interest CheckingID0061")
    first = share + summary + "Interest CheckingID0061 Transaction Detail\n" + HEADING
    continued = "Interest CheckingID0061 Continued from previous page.\n" + HEADING
    selection = select_checking_table([first, continued])
    assert selection.heading_lines == ((0, 7), (1, 1))


@pytest.mark.parametrize(
    "pages",
    [
        [SUMMARY],
        [SUMMARY, HEADING],
        [FIRST + "\n" + HEADING],
        [FIRST, HEADING],
        [FIRST, "Savings Transaction Detail Continued\n" + HEADING],
        [FIRST, "Information", CONTINUED],
        [SUMMARY + "Savings Beginning Balance $1.00-\n" + HEADING],
        [SUMMARY + "Savings Transaction Detail\n" + HEADING],
        [FIRST, "Savings Transaction Detail Continued\n" + CONTINUED],
        [FIRST + "\nSavings Beginning Balance $5.00-"],
        [FIRST + "\nSavings Transaction Detail"],
    ],
)
def test_unassociated_or_ambiguous_tables_are_rejected(pages):
    with pytest.raises(ValueError):
        select_checking_table(pages)


def test_matching_continuation_is_not_a_second_account():
    pages = [FIRST, "Interest Checking Continued unrelated page text\n" + HEADING]
    assert len(select_checking_table(pages).heading_lines) == 2


def test_unlabelled_single_page_table_is_rejected():
    with pytest.raises(ValueError, match="associate"):
        select_checking_table([SUMMARY + HEADING])


@pytest.mark.parametrize(
    "label",
    ["Other Interest Checking", "Premium Interest Checking"],
)
def test_other_checking_account_continuation_is_not_a_substring_match(label):
    with pytest.raises(ValueError, match="continuation|account"):
        select_checking_table([FIRST, f"{label} Continued\n" + HEADING])


def test_unlabelled_first_table_can_be_identified_by_its_continuation():
    selection = select_checking_table([SUMMARY + HEADING, CONTINUED])
    assert len(selection.heading_lines) == 2
