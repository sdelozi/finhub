# Core delivery stories

These are small, sequential slices toward the [core outcome](core-roadmap.md).
Statuses describe the current working tree, not released or committed work.
Each story is done only when its acceptance checks pass. Use fictional test
data and keep the private original-layout PDF out of Git.

## Completed foundation

### FH-001: Isolate application tests — Done

- Tests import the application using an in-memory engine and session factory;
  they do not use the user's local database.
- A committed upload in one test does not leak into the next test.
- Evidence: `tests/test_database_isolation.py` and
  `tests/test_synthetic_midamerica_pdf.py`.

### FH-002: Exercise actual PDF extraction — Done

- A fictional multipage PDF with graphical objects and an independently
  specified expected CSV is parsed and uploaded with all 18 expected rows.
- A private original-layout working copy also matched these fictional rows,
  but contains retained original material and is not approved for sharing.
- Evidence: `tests/test_synthetic_midamerica_pdf.py` and a local private check.

### FH-003: Report some incomplete PDF extraction — Done

- Reject pages with no extractable text and unrecognized date-leading
  transaction-like lines, with a page number but without transaction contents.
- A rejected single-file upload persists no account, statement, or transaction.
- Evidence: `tests/test_midamerica_pdf_unparsed.py`.
- Limit: these checks do not detect every possible omitted or malformed row.

## First PDF-to-CSV workflow

### FH-004: Reject an unsupported transaction heading — Done

- A PDF with a statement period but without the recognized transaction table
  heading fails explicitly rather than returning an empty transaction list.
- With a valid zero-activity checking summary, a recognized heading with no
  rows returns an empty list; upload reports that no transactions were found.
- Rejection does not expose statement text or persist partial records.
- Verify parser and upload behavior using fictional tests and rerun the
  representative fictional PDF test.
- Evidence: targeted parser and upload suite: 66 passed; the private-layout
  working copy also returned all 18 expected fictional rows and balances.

### FH-005: Verify transaction-date years — Done

- Determine the year of each PDF row from the statement's start and end dates,
  including a December-to-January period.
- Reject invalid, out-of-period, or ambiguous dates without disclosing row
  contents. Cover cross-year, leap-day, and ordinary periods with tests.
- Preserve accepted same-year behavior; review old mock tests that use dates
  outside their stated periods before changing the contract.
- Evidence: 281 backend tests passed before the final cross-year upload test;
  that test and the representative PDF suite passed in a focused 18-test run.
  The private-layout copy required its fictional period to be corrected; the
  corrected private copy matched all 18 expected rows and balances locally.

### FH-006: Reconcile supported statement summaries — Done

- Define which account section and summary fields are authoritative; avoid
  assuming the second balance always identifies the intended account.
- When a supported section supplies counts, totals, and balances, verify them
  with exact decimal arithmetic and reject discrepancies without returning
  partial success.
- Test missing/ambiguous summaries, mismatched counts and amounts, and the
  private-layout copy locally. Do not claim completeness without reconciliation.

#### FH-006a: Exact reconciliation rules — Done

- Given one explicitly selected account summary and its transaction rows,
  compare deposit and withdrawal counts and totals, plus opening and closing
  balances, using exact decimal arithmetic.
- Include dividends in deposits; reject mismatches, invalid money, and
  unsupported or zero-value transactions without revealing financial values.
- Synthetic tests cover matching, each discrepancy, fractional cents,
  duplicates, and deposit/withdrawal cancellation.
- Initially a standalone foundation; FH-006b2 now connects it to PDF parsing.
- Evidence: focused tests pass; the private-layout fictional transaction
  amounts also matched a separately supplied fictional summary locally.

#### FH-006b: Select the account section and enforce reconciliation — Done

- Identify one supported summary and its corresponding transaction table
  using section labels, not balance occurrence order. Reject missing or
  ambiguous associations.
- Wire FH-006a into PDF parsing and reject single-file uploads on mismatch.
- Verify with the private-layout copy locally and comprehensive synthetic
  tests, updating existing mock fixtures to use internally consistent data.

##### FH-006b1: Extract the labelled checking summary — Done

- Extract one checking summary by its account label, without relying on the
  order of unrelated account balances. Reject missing, malformed or ambiguous
  summary fields; handle text interleaved with the summary and adjacent counts.
- This extractor alone does not establish which transaction table belongs to
  the summary; FH-006b2 connects it to PDF parsing.
- Evidence: focused summary, reconciliation and fictional PDF tests pass;
  the private-layout fictional summary also reconciles with the independently
  specified fictional transactions in a local check.

##### FH-006b2: Associate and reconcile the transaction table — Done

- Establish a defensible link between the extracted summary and a single
  supported transaction table, including continuations; reject ambiguity.
- Enforce exact reconciliation before returning parsed PDF rows and test
  rejection without persistence. Update old mock statements as needed.
- Implemented: identify the labelled checking summary; require the first
  table on that page after the summary to have a matching transaction-detail
  label or a matching continuation on the immediately following page.
  Continuation labels must match at the start of the line, not merely contain
  the checking label. Reject unlabelled single-page tables and several
  conflicting sections, and reconcile counts, totals and balances before
  returning rows. Invalid and zero transaction amounts are rejected.
- Evidence: the synthetic account-association suite passes, including matching
  and conflicting table labels, wrong continuations, unlabelled single-page
  tables, and upload rejection without persistence. A local check confirms that
  the private-layout fictional copy reconciles and matches all expected rows.
- Supported scope is explicit: the first table follows the labelled checking
  summary and is either directly labelled or paired with an exact matching
  continuation on the next page. Extracted text provides no unique account-number
  identifier in the private copy, so two accounts with the same product label
  remain a known layout limitation rather than a verified account identity.
  Reconciliation also does not prove support for different layouts or institutions.

##### FH-006b3: Verify printed running balances — Done

- Check every parsed PDF row's printed balance, in order, against the opening
  balance and exact integer-cent transaction amounts. Reject discrepancies
  before a single-file upload persists anything.
- Tests cover discrepancies on both pages, offsetting amount errors that
  preserve summary totals, dividends, exact precision and non-disclosing
  errors. The private fictional PDF's 18 balances also match locally.
- This corroborates consistency but does not independently prove account
  identity or support for layouts that calculate balances differently.

### FH-007: Preserve repeated transactions — Done

- Identical legitimate rows within one newly imported statement are both
  inserted; deduplication uses only transactions that existed before that upload.
- Reimporting the same filename for the same account and statement period
  adds no statement or transaction and reports every source row skipped.
- Uploading a differently named overlapping statement skips the existing
  transaction keys and creates no redundant statement record.
- Evidence: upload tests cover repeated rows, exact reimports and overlapping
  files; existing duplicate-upload and integration tests remain green.

### FH-008: Export consolidated local CSV — Done

- Added `GET /api/export/csv` with optional month, year and account filters.
  With no filters, it exports every stored transaction.
- The CSV preserves transaction IDs, dates, account and source-statement
  provenance, raw descriptions, signed amounts, transaction types, categories,
  notes and excluded status. Repeated rows and excluded rows are retained.
- Tests verify exact reopening fields, commas and quoting, repeated rows,
  multiple statements, filters and an empty database export.
- Existing imports may already have omitted or misparsed transactions; export
  does not retroactively restore data absent from the database.

### FH-009: Validate the end-to-end workflow — Done

- Synthetic PDF upload now round-trips through the local CSV export and retains
  all 18 expected fictional rows and their source provenance.
- Repeated-row, overlapping-file and exact-reimport behavior is covered.
- Unsupported files fail explicitly. Multi-file uploads no longer commit an
  earlier file when a later file fails; staged database work is rolled back.
- Known limitation: this validates the supported fictional 1st MidAmerica PDF
  and existing synthetic CSV layouts, not every real bank or institution file.

### FH-010: Personal-use 1st MidAmerica acceptance — Done

- Accepted 2026-12-17: Feb–Nov 2026 (10 PDFs, 213 rows) uploaded; per-month
  counts, deposit/withdrawal totals, balance chain and open-to-close net all
  reconcile; user spot-checked the CSV. `is_excluded` stays in the export for
  now (58 rows flagged as Internal Transfer); revisit later.

- The supported layout is the 1st MidAmerica checking-account PDF that was
  locally inspected and is represented by the fictional private-layout copy.
- Upload one real, current or recent checking statement through the local app.
  Do not commit the statement or paste its financial contents into chat.
- Open the local CSV export and manually compare it with the statement for:
  every transaction date and description; signed debit/credit amounts; repeated
  legitimate rows; statement opening and closing balances; and source filename.
- Reupload the same PDF and verify that no duplicate statement or transaction
  is added. Then open Excel or Google Sheets and confirm the CSV has one header
  and one row per stored transaction, with no extra blanks or broken commas.
- Record only non-sensitive pass/fail evidence: filename pattern, page count,
  transaction count, opening/closing reconciliation, reupload behavior and
  whether the layout was accepted or rejected.
- Automated/local evidence completed for `document.pdf`: the parser and API
  accepted the 1st MidAmerica checking statement, and February 2026 CSV export
  contains 18 stored rows from one source statement. Reuploading the same PDF
  returns `0 imported` and `18 skipped_duplicates`, with no added transaction
  row count.
- The remaining acceptance step is manual: open `http://127.0.0.1:8000/api/export/csv?month=2&year=2026&account_id=2`
  and compare the downloaded rows with the original statement. The account ID
  is derived from the local database and should be treated as an implementation
  detail. Do not paste transaction values or the statement into chat.
- Real-statement finding (Feb–Nov 2026, 10 PDFs): later statements add an
  account-ID suffix glued to the label (letters + digits after "CHECKING"), a
  BASIC SHARE table before the checking summary, and a trailing image-only
  page. The parser now supports these, still reconciling exactly; all 10
  parse locally (counts 17–26 rows each). 378 tests pass.
- This story is complete only after the user confirms the real statement's
  transaction rows and export, and the observed layout is documented locally.

### FH-011: Private fictional fixtures from real statements — Done

- `backend/tools/make_fictional_statement.py SRC DEST [--seed N]` makes a
  layout-preserving copy of a 1st MidAmerica PDF with fake descriptions,
  amounts, balances, totals, mailing name/address, joint-owner name and
  member/account digits, keeping graphics and structure. It verifies the app
  parser reconciles the copy, checks for leaked originals, and writes
  `DEST.expected.csv`.
- Generated (git-ignored) for statements 4, 7, 9 (image-only trailing page) and
  11 in `pdfParseExample/PRIVATE_fictional_1ma-N.pdf`.
- `test_private_fictional_statements.py` checks them and skips when absent.
- These copies are private and not sanitized (images and disclosures are
  retained): never commit or share them.
- Capital One Savor check: the real CSV's 35 rows and net total match the
  database exactly (no duplicates, blanks or excluded rows) and export through
  `/api/export/csv` with the same columns.

After this workflow is reliable, create separate small stories for each
prioritized institution, CSV or spreadsheet input, PDF layout, and any UI.

### FH-012: Content-based PDF detection and Capital One Savor PDF parser � Done

- PDFs are identified from their text, never their file name; unknown PDFs
  fail with a clear error instead of being treated as 1st MidAmerica.
- `parsers/capital_one_pdf.py` parses payments/credits, transactions, fees and
  interest, resolves years across the Dec/Jan boundary (post date must fall in
  the billing cycle), and reconciles section totals and the Account Summary
  exactly (previous - payments - other credits + purchases + cash advances +
  fees + interest = new balance). Starting/ending balances are previous/new.
- All 11 real statements (Dec 21 - Nov 19) reconcile locally and chain: each
  ending balance equals the next starting balance.

### FH-013: Capital One fictional fixtures � Done

- `backend/tools/make_fictional_capital_one.py SRC DEST [--seed N]` rewrites descriptions, amounts, totals, balances, name, address and card digits while keeping layout and graphics; it re-parses the copy, checks reconciliation and leaks, and writes `DEST.expected.csv`.
- Generated (git-ignored, private) `PRIVATE_fictional_cap1-{1,5,9,11}.pdf`: Dec/Jan boundary with interest, Apr-May, Aug-Sep, and the statement with a fee (8 pages).

### FH-014: Apple Card PDF parser - Done

- `parsers/apple_card_pdf.py` parses payments and transactions (full dates), the Daily Cash Adjustment clawback on returns (counted as a charge), and interest, and reconciles exactly: previous total balance + payments + charges/credits/returns + interest = total balance.
- Detected from content ("Apple Card Customer" + Goldman Sachs). All 11 real statements reconcile and chain.
- Fictional fixtures: `backend/tools/make_fictional_apple_card.py` (same approach as Capital One; also fails if a real amount of $10+ survives). Generated private `PRIVATE_fictional_apple-{1,6,9,11}.pdf` (6 includes a return with Daily Cash Adjustment). No real statement has interest, so that path is covered only by synthetic tests.

### FH-015: Discover PDF parser and header-first CSV detection - Done

- `parsers/discover_pdf.py` parses Account Activity PDFs. These carry no balances, so validation is structural: activity period required, every dated line must parse, every row inside the period, at least one row.
- Detected from content ("Activity Period:" + Post Date + Description). CSV detection now checks headers first and falls back to file name.
- All 7 real PDFs and 7 CSVs parse with neutral file names, and each PDF/CSV pair yields identical rows. Importing both for one period is safe: uploading each real pair PDF first then CSV through the API imported the rows once and skipped all on the second file (checked locally on all 7 pairs). Existing overlap test covers different file names.
- Fictional fixtures: `backend/tools/make_fictional_discover.py`; private `PRIVATE_fictional_disc-{1,2,5}.pdf`.

### FH-016: Citi PDF parser - Done

- `parsers/citi_pdf.py` parses Citi card statements. Detected from content ("www.citi(cards).com" + "Billing Period:"), never the file name.
- Strict: summary (previous, payments, credits, purchases, cash, fees, interest, new) must reconcile to the listed rows and section totals; every post date must fall inside the billing period. Interest, shown only as a total, becomes a synthetic "Interest Charged" row (covered by synthetic tests only; no real statement has interest).
- All 9 real PDFs parse with a neutral file name and chain balance to balance.
- Fictional fixtures: `backend/tools/make_fictional_citi.py`; private `PRIVATE_fictional_citi-{1..4}.pdf`.

### FH-017: Chase PDF parser - Done

- `parsers/chase_pdf.py` parses Chase card statements (Amazon Prime Visa layout). Detected from content ("chase.com" + "Opening/Closing Date"), never the file name; account name "Chase Prime Visa" matches the CSV parser.
- Strict: previous - payments/credits + purchases + fees + interest must equal the new balance, the credit and purchase sections must match the summary, and every date must fall inside the statement period. Cash advances and balance transfers are rejected (no sample). The rewards "PURCHASES AND REDEMPTIONS" table is points redemptions, not transactions, and is ignored. Interest is a synthetic row (synthetic tests only; no real statement has interest).
- All 10 real PDFs parse with a neutral file name and chain balance to balance.
- Fictional fixtures: `backend/tools/make_fictional_chase.py`; private `PRIVATE_fictional_chase-{1..4}.pdf` (with rewards table, no-payments cases).

### FH-018: Remove unverified CSV parsers - Done

- Removed the Chase, Citi and Apple Card CSV parsers (written without real samples; PDF parsers cover them) and the file-name detection fallback. Files are identified by content only.
- 1st MidAmerica CSV is detected by its `Date,Description,Amount,Balance` header. Capital One CSV and 1st MidAmerica CSV remain unverified against real samples.
- API/integration tests now use Capital One CSV as the vehicle. 378 tests pass.

### FH-019: Bulk real-statement upload check - Done

- Uploaded all 56 real PDF/CSV statements through `/api/upload` in batches of 10 into a throwaway in-memory DB (nothing written to `data/`). Every file parsed: Apple Card 11 statements/138 rows, Capital One Savor 11/398, Chase 10/64, Citi 9/115, Discover 7/66, 1st MidAmerica 1/18.
- Discover PDFs plus CSVs for the same periods added no extra rows (no double count). A second full pass imported 0 rows.
- Uploads are all-or-nothing per request: one unrecognised file (a previously exported spreadsheet) rejected its whole batch with a clear error.

### Queue

- Next story to be chosen.
