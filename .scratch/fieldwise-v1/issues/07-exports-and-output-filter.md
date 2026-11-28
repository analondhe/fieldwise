# 07: Exports and output filter

**What to build:** For a confirmed run, the user can download results as JSON, CSV, or Parquet from the UI or API. Only fields that were defined and selected at confirmation appear in the output. JSON includes per-field value, status, page, source text, and edited flag. CSV/Parquet contain clean values in a main file plus a separate lineage file. Exports are generated from stored values without re-extraction.

**Blocked by:** 06

**Status:** ready-for-agent

- [ ] Output filter is a deterministic allowlist of defined ∩ selected fields
- [ ] JSON: one object per document with value, status, page, source text, edited per field
- [ ] CSV and Parquet: main file (one row per document: document ID, filename, selected fields) + lineage file (document × field: status, page, source text, edited, original model value), delivered as a zip
- [ ] Parquet columns are typed (decimal for money, date for dates)
- [ ] Flagged fields that the user kept are exported, with status preserved in lineage
- [ ] Export is rejected for unconfirmed runs
- [ ] Export UI lets the user pick a format and download
- [ ] API tests assert file contents, Parquet types, excluded fields absent, and model call count unchanged by export
