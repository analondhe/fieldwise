# 03: Source check and lineage

**What to build:** Every extracted value comes with the page number and verbatim source text the model used. Fieldwise extracts the PDF's text layer locally and checks that the source text actually appears in the document. Values that pass all checks are `verified`; values whose source text cannot be found are `unverified`. The user can see the page and source text for any value.

**Blocked by:** 02

**Status:** done (2026-11-28)

- [x] Model output includes page and source text per field; both are persisted
- [x] Local per-page text extraction runs for every document
- [x] Source check uses normalized (case/whitespace/punctuation-insensitive) containment on the reported page, falling back to the whole document
- [x] Pages with no text layer (scans) yield `unverified` for fields sourced from them
- [x] Status precedence is enforced: `missing` → `invalid` → `unverified` → `verified`
- [x] Results UI shows page and source text for each value
- [x] API tests cover verified, fabricated source text (unverified), wrong page but text elsewhere (verified via fallback), and precedence

**Notes (2026-11-28):**
- Owner decisions ([ADR 0017](../../../docs/adr/0017-source-check-rules.md)): `verified` also requires the value (as printed) to appear in its source text (list items: anywhere in the document); results show the page where the source text was found, with the model's page kept as `original_page`.
- Matching: NFKC, case-folded, letters and digits only. Reported page first, then all pages.
- Results add `original_page`; `status_detail` explains unverified values and page corrections. Migration 2 adds the column.
- New fixtures: `musterhosting_invoice_2_pages.pdf` (originally a real invoice from invoice2data, MIT; replaced on 2026-11-30 by a generated fictional one) and `azure_interior_invoice_scanned.pdf` (rendered image, no text layer); see `api/tests/fixtures/README.md`.
- Tests: `api/tests/test_source_check.py` (140 tests in total).
- Found while testing: dates with non-English month names (`7. Mai 2014`) are `invalid`; see HANDOFF open items.
