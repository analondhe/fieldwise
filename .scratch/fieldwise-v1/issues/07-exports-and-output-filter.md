# 07: Exports and output filter

**What to build:** For a confirmed run, the user can download results as JSON, CSV, or Parquet from the UI or API. Only fields that were defined and selected at confirmation appear in the output. JSON includes per-field value, status, page, source text, and edited flag. CSV/Parquet contain clean values in a main file plus a separate lineage file. Exports are generated from stored values without re-extraction.

**Blocked by:** 06

**Status:** done (2026-11-30)

- [x] Output filter is a deterministic allowlist of defined ∩ selected fields
- [x] JSON: one object per document with value, status, page, source text, edited per field
- [x] CSV and Parquet: main file (one row per document: document ID, filename, selected fields) + lineage file (document × field: status, page, source text, edited, original model value), delivered as a zip
- [x] Parquet columns are typed (decimal for money, date for dates)
- [x] Flagged fields that the user kept are exported, with status preserved in lineage
- [x] Export is rejected for unconfirmed runs
- [x] Export UI lets the user pick a format and download
- [x] API tests assert file contents, Parquet types, excluded fields absent, and model call count unchanged by export

**Notes (2026-11-30):**
- Details in [ADR 0021](../../../docs/adr/0021-export-details.md): `GET /v1/runs/{id}/export?format=json|csv|parquet` (409 `run_not_confirmed`, 422 `invalid_format`); one output-filter function (`exports.exported_fields`) used by every writer; failed documents only in the manifest/JSON; lists in CSV as JSON arrays; Parquet money decimal128(38, s), dates date32, numbers float64; each zip has `manifest.json`; built files cached in `data/exports/<run_id>/` (byte-identical on repeat).
- Web: export panel on confirmed runs (`components/export-panel.tsx`).
- Live check: real Qwen run of both sample invoices → confirmed → all three downloads in Chrome; Parquet loaded in DuckDB as DATE / DECIMAL(38,2) / VARCHAR[].
- Tests: `api/tests/test_exports.py` (203 tests in total).
