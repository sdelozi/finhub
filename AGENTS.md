# FinHub project instructions

## Goal and scope

Prioritize reliable, local statement-to-spreadsheet processing. The current
architecture and backlog are described in [docs/core-roadmap.md](docs/core-roadmap.md).
Do not expand the UI, categorization, dashboard, or integrations ahead of the
core workflow unless requested.

## Financial data

- Treat statements, transactions, account identifiers, database contents,
  exported spreadsheets, credentials, and logs containing them as sensitive.
- Use synthetic fixtures in tests and documentation. Do not commit real
  statements or derived financial data, or send them to external services
  without explicit authorization.
- Preserve existing user files and the local database. Inspect test setup for
  production database side effects before running tests.

## Engineering

- Work in small, independently verifiable stories with explicit acceptance
  criteria. Preserve existing behavior unless a story explicitly changes it.
- Never silently omit transactions or claim completeness based only on a
  parser returning rows. Surface unsupported layouts and extraction problems.
- Use institution- and layout-specific adapters where needed, with synthetic
  expected-output tests. Keep source provenance and report uncertainty.
- Read [docs/harness.md](docs/harness.md) before changing the harness. Do not
  claim token, cost, or quality improvements without comparative evidence.
