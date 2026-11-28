# 08: Table field type end to end

**What to build:** A user can define a table field (e.g. line items) with scalar sub-fields. The agent extracts rows, each cell gets type checks and a status, the user can view and edit rows in the review grid, and exports include tables: nested in JSON, and as a separate file per table field in CSV/Parquet linked to the main file by document ID and row index.

**Blocked by:** 07

**Status:** ready-for-agent

- [ ] Builder supports table fields with scalar sub-fields (no nested tables); validation rejects tables with no sub-fields
- [ ] Runtime schema and extraction support tables; each row carries page and source text
- [ ] Per-cell type checks and source check produce statuses; the table field's overall status is the worst of its cells
- [ ] Review grid shows a row count per table cell and opens a row editor; edits are re-validated
- [ ] JSON nests rows; CSV/Parquet write one file per table field with document ID and row index; lineage covers table cells
- [ ] API tests cover table extraction, cell statuses, row edits, and table export files
