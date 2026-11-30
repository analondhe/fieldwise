# 0021: Export details

Date: 2026-11-30 · Status: accepted · Refines: [0009](0009-export-formats-and-lineage.md), [0006](0006-output-filter-allowlist.md)

## Context
ADR 0009 fixed the export formats (JSON with lineage; CSV/Parquet as a zip of a clean main file and a lineage file). Building them needed a few smaller choices.

## Decision
- **Endpoint.** `GET /v1/runs/{id}/export?format=json|csv|parquet`, only for `confirmed` runs (`409 run_not_confirmed` otherwise). Exports are built from stored values (never re-extracted) and written under `data/exports/<run_id>/`; a confirmed run is frozen, so a built file is reused.
- **Output filter.** One function decides the exported fields: those defined for the run **and** included at confirmation, in definition order. Every writer (JSON, main file, lineage file, manifest) uses only that list.
- **Failed documents** have no values. They are left out of the CSV/Parquet main and lineage files and listed in `manifest.json`; the JSON export includes them with `state: "failed"` and the error.
- **Main file** (one row per document): `document_id`, `filename`, then one column per exported field, holding the stored value (normalized; a flagged value the user kept is exported as is).
- **Lineage file** (one row per document × exported field): `document_id`, `filename`, `field`, `status`, `status_detail`, `page`, `original_page`, `source_text`, `original_value`, `edited`, `retried`.
- **Types.** CSV: dates ISO 8601, money as a plain decimal, booleans `true`/`false`, lists as a JSON array string. Parquet: text → string, number → float64, money → decimal128(38, s) with s the largest scale in the column (at least 2), date → date32, boolean → bool, list of text → list<string>; lineage `page` int32, flags bool.
- **Table fields** (added by [0022](0022-table-fields.md)): left out of the main file, written to `tables/<field>` files; lineage gains `row_index` and `sub_field` columns.
- **`manifest.json`** in each zip: run ID, confirmation and export times, exported fields with their types, excluded fields, documents (exported and failed), format version.

## Consequences
- Files load directly into spreadsheets, DuckDB, or a warehouse; the manifest makes a zip self-describing.
- Excluded fields can't leak: there is a single allowlist and tests assert their absence from every file.
