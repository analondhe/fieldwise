# 03: Source check and lineage

**What to build:** Every extracted value comes with the page number and verbatim source text the model used. Fieldwise extracts the PDF's text layer locally and checks that the source text actually appears in the document. Values that pass all checks are `verified`; values whose source text cannot be found are `unverified`. The user can see the page and source text for any value.

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] Model output includes page and source text per field; both are persisted
- [ ] Local per-page text extraction runs for every document
- [ ] Source check uses normalized (case/whitespace/punctuation-insensitive) containment on the reported page, falling back to the whole document
- [ ] Pages with no text layer (scans) yield `unverified` for fields sourced from them
- [ ] Status precedence is enforced: `missing` → `invalid` → `unverified` → `verified`
- [ ] Results UI shows page and source text for each value
- [ ] API tests cover verified, fabricated source text (unverified), wrong page but text elsewhere (verified via fallback), and precedence
