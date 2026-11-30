# 08: Table field type end to end

**What to build:** A user can define a table field (e.g. line items) with scalar sub-fields. The agent extracts rows, each cell gets type checks and a status, the user can view and edit rows in the review grid, and exports include tables: nested in JSON, and as a separate file per table field in CSV/Parquet linked to the main file by document ID and row index.

**Blocked by:** 07

**Status:** done

- [x] Builder supports table fields with scalar sub-fields (no nested tables); validation rejects tables with no sub-fields
- [x] Runtime schema and extraction support tables; each row carries page and source text
- [x] Per-cell type checks and source check produce statuses; the table field's overall status is the worst of its cells
- [x] Review grid shows a row count per table cell and opens a row editor; edits are re-validated
- [x] JSON nests rows; CSV/Parquet write one file per table field with document ID and row index; lineage covers table cells
- [x] API tests cover table extraction, cell statuses, row edits, and table export files

**Notes (2026-11-30):**
- Owner's choices, recorded in [ADR 0022](../../../docs/adr/0022-table-fields.md): blank cells of optional sub-fields don't count toward the table status (a blank required cell makes it `missing`); a row edit keeps the status of unchanged cells (`source_row` links an edited row to the row it came from); lineage gains `row_index` and `sub_field` columns.
- Model output per table: `{"rows": [{"cells", "page", "source_text"}]}`, with the row's own line as the quote. Each cell is checked like a scalar field against that quote (`api/src/fieldwise/tables.py`). A retried table also wins a status tie if more cells are verified.
- Exports: `tables/<field>.csv|parquet` with `document_id`, `row_index`, typed sub-field columns; tables left out of `main`; JSON nests rows with per-cell lineage.
- Web: table type + column editor in the field builder (`line_items` is now a starter field); grid shows "N rows" and the number of cells to check; the cell sheet widens into a row editor (`components/table-rows-editor.tsx`): per-cell colours, row page and quote, edit/add/delete rows, revert.
- Live check (Qwen via OpenRouter): German 2-page invoice 7 rows / 28 cells verified across both pages. Sample invoice: quantities first came back as `1.00 kg` (invalid, retry didn't fix it); after the number hint gained "without any unit after it", 4 rows / 16 cells verified on the first call. Edit, revert, confirm, and CSV/Parquet export checked in the browser and via the API; the table Parquet joins to `main` in DuckDB with DECIMAL columns.
- Also fixed: duplicating a field in the builder lost its React key (`...init` overwrote the generated key).
- Tests: `api/tests/test_tables.py` (240 tests in total).
