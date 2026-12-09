# Architecture decisions

## Preserve legacy JSON and share analysis rules

Keep SQLite additive alongside the existing JSON files. Reuse parser and detector functions instead of maintaining separate CLI and API scoring rules. Preserve quarantine evidence independently of current classification so reviewers can see the basis for each decision.

## Import with backups and stable keys

1. Confirm which repository scope owns the legacy records. Take timestamped copies of both source files and record their hashes. Capture report references and flag missing XML separately from missing history.
2. Validate both copies against the observed schema and preview record counts and conflicts. Preserve the original case records, including multiple observations for one identity in a run and data for incomplete invocations. Preserve quarantine reasons and supporting run IDs.
3. Import in a database transaction. Key runs by scope and legacy run ID, cases by imported run and case position, and legacy quarantine entries by scope, identity, and source timestamp. Record which source snapshot supplied the data. Identical reimports should add zero rows. Surface differing payloads under the same key as conflicts for review.
4. Verify counts, IDs, diagnostics, and analysis against the source snapshot. Run the import twice on a disposable database to check idempotency. Confirm source hashes before and after and report any concurrent source changes. The source files and backups remain available for recovery.

## Decisions for upcoming stages

- Confirm the default legacy repository scope. The source schema lacks a repository ID and cannot reliably distinguish revision or environment changes within a test's history.
- Verify pytest identity mapping across the xUnit format emitted by CI and the xUnit 1 reports emitted by the repeat runner. Use fixtures for parameterized names and missing file paths before merging identities automatically.
- Confirm compatible dependency and runtime versions when each layer is implemented. Stage 0 observed Windows Python 3.13.5 locally and Python 3.12 in the Ubuntu workflow.
