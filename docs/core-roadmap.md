# Core statement processing roadmap

## Outcome

Given multiple supported bank and credit-card statements, produce one editable
spreadsheet containing an itemized, traceable list of their transactions.
Prioritize correctness and explicit limitations over format coverage. A
supported layout is one with concrete fixtures and expected results, not every
file from an institution or every file with a particular extension.

The immediate interface can use the existing backend; a polished UI and
additional finance features are deferred. Start with 1st MidAmerica PDF
statements and a local CSV suitable for import into Google Sheets. The exact
statement layout and how the user will supply safe representative examples
still need to be established.

## Starting assessment

- Keep and incrementally improve this repository rather than starting over:
  the backend has institution-specific CSV parsers, an upload endpoint, and
  synthetic tests. Existing uncommitted PDF work should be preserved and
  evaluated, not treated as verified support.
- Detection currently assigns every PDF and OFX/QFX file to 1st MidAmerica.
  The PDF parser recognizes a specific text layout, rejects missing table
  headings and pages without extracted text, and reports unrecognized date-leading lines after the
  transaction heading. Other unmatched lines can still be missed, so these
  checks do not prove completeness. Image-only PDFs and other layouts are not
  established as supported. A fictional three-page PDF and independent expected CSV exercise
  real extraction and upload, but do not establish completeness for real files
  or other layouts.
- PDF transaction dates are resolved against the statement period, including
  across year boundaries; invalid, ambiguous, and out-of-period dates are
  rejected. The supported checking layout now reconciles counts, totals and
  balances and each printed running balance before returning PDF rows, using
  exact integer-cent amounts. An
  unlabelled first transaction table is accepted only with a matching
  continuation on the next page, but this is a layout assumption and a
  product label is not a unique account identifier. Upload deduplication can
  still drop rows after reconciliation.
- Current behavior is not a complete itemized export: Apple Card payments are
  skipped; upload deduplicates by account, date, description, and amount,
  potentially collapsing legitimate identical transactions; transaction
  listing hides excluded rows by default. Existing Google Sheets export is
  monthly and requires an external service. No local Excel input or local
  spreadsheet export is established.
- Application import creates tables. Test setup now replaces the application
  engine and default session factory with an in-memory database before
  importing the application; production database behavior is unchanged.

## Delivery stories

The actionable, status-tracked queue and acceptance criteria are in
[core-stories.md](core-stories.md). The milestones below give broader context;
they are not individually complete stories.

Complete stories in small changes, with acceptance tests written from
synthetic, independently specified expected results. Story order after the
foundation depends on the user's actual statement formats and priorities.

1. **Safe test isolation (implemented).** Application tests must use an isolated temporary
   or in-memory database from import through teardown, without connecting to
   or modifying the user's database. Verify isolation with an explicit test.
2. **Agree on the first end-to-end contract.** Specify the first PDF
   layout, interface, fields, amount signs,
   handling of duplicates and errors, and fixture acceptance criteria.
3. **First reliable import.** Process a representative synthetic statement of
   that layout. Assert every expected date, description, amount, and source;
   preserve repeated legitimate rows and report unsupported or unparsed data.
   Include malformed and unsupported cases.
4. **Editable consolidated export.** Export multiple supported statements
   together, including all parsed transaction types and source provenance.
   Verify exact row values and counts by reopening the output in an independent
   reader; clearly report failures rather than producing a partial success.
5. **Harden PDF support.** For a prioritized institution and statement layout,
   test actual synthetic PDF extraction end to end, including page boundaries,
   multiline descriptions, year boundaries, and unsupported or image-only
   documents. Define and test reconciliation where statement totals allow it.
6. **Expand formats and layouts.** Add each prioritized CSV, spreadsheet,
   PDF, or other format as a separate tested story. Do not assume one parser
   covers every layout or that filename alone proves an institution.
7. **Operational reliability.** Make repeat imports, partial failures, data
   retention, recovery, and privacy behavior explicit and testable before
   calling the workflow dependable.

The fictional PDF and CSV files in `backend/tests/fixtures/` contain invented
transactions. The PDF is reproducible with `backend/tests/synthetic_midamerica_pdf.py`.
It models three pages, transaction distribution, summaries, graphical objects,
and a dense informational page. The single-column transcription mirrors the
source spreadsheet's format; a separate structured CSV specifies expected
transactions. These are independently fabricated approximations, not a
redacted copy or proof of real-statement accuracy. In particular, graphical
artwork, typography, and detailed placement are not identical to the original.

## Open decisions

- Which 1st MidAmerica PDF layout and transaction sections are in scope first?
- How should repeated imports be distinguished from genuinely repeated
  transactions? Do not discard either silently while this remains unresolved.
- What evidence can the user provide safely? Prefer fabricated or redacted
  examples with independent transaction counts and totals; do not put real
  statements in Git or external services.
