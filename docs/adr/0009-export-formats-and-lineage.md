# 0009: Export formats, lineage file, and table fields

Date: 2026-11-27 · Status: accepted

## Decision
- JSON: per document, each field as value + status + page + source text + edited; table fields nested.
- CSV and Parquet: a main file (one row per document) with clean values only; a separate lineage file (one row per document × field); one file per table field linked by document ID and row index. Delivered as a zip.
- Parquet columns are typed (decimal for money, date for dates).

## Consequences
- Clean outputs load directly into spreadsheets and warehouses.
- Provenance is preserved without cluttering the data.
