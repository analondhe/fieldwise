# 0022: Table fields

Date: 2026-11-30 · Status: accepted · Refines: [0005](0005-deterministic-statuses.md), [0009](0009-export-formats-and-lineage.md), [0017](0017-source-check-rules.md), [0019](0019-retry-with-reasons.md), [0020](0020-review-edits-selection-confirm.md), [0021](0021-export-details.md)

## Context
The spec has a `table` field type (e.g. line items) whose rows have scalar sub-fields, with per-cell checks, a row editor, and one export file per table. Building it needed choices about what the model returns, how cells get statuses, how edits behave, and how tables appear in lineage.

## Decision
- **Definition.** `type: "table"` with `sub_fields`: a non-empty list of field definitions of type text, number, money, date, or boolean (no lists, no nested tables), unique names ignoring case, at most 30. Sub-fields are validated like fields (pattern and allowed values on text). `sub_fields` on any other type is an error.
- **Extraction.** In the runtime schema a table is `{"rows": [{"cells": {sub: string|null}, "page", "source_text"}]}`; each row's `source_text` is that row's own line. Cells of undefined sub-fields are dropped at parse time (output filter), and blank rows are dropped.
- **Cell statuses.** Each cell goes through the same type check and source check as a scalar field, against its row's source text: a cell is `verified` only if the row's quote is in the text layer and the cell's value is in the quote. The row's page is corrected to where the quote was found.
- **Table status** = the worst counted cell (`missing` → `invalid` → `unverified` → `verified`). Blank cells of **optional** sub-fields don't count; a blank cell of a **required** sub-field makes the table `missing` (owner's choice). A table with no rows is `missing`. The status detail names the first worst cell (`Row 2, unit_price: …`).
- **Retry.** A table that isn't verified is asked for again in full, with the code-generated reason. The retried table replaces the original if its status is better, **or** its status is the same and more cells are verified.
- **Row edits.** A table edit sends the full list of rows: `{"cells": {...}, "source_row": index|null}`, where `source_row` points at the current row it came from. A cell unchanged from its source row keeps its status and lineage; a changed or new cell is type-checked and, if valid, becomes `unverified` and `edited` (owner's choice: editing one cell doesn't throw away the other cells' verification). Rows can be added, deleted, and reordered; a row with every cell cleared is dropped. Malformed edits (not a list, unknown sub-field, bad `source_row`) are rejected with `422 invalid_review_changes`. Revert restores the model's rows.
- **Exports.** JSON nests rows (`row_index`, `values`, per-cell `status`, `status_detail`, `edited`, `original_value`, and the row's `page`, `original_page`, `source_text`). CSV/Parquet: tables are left out of `main` and written to `tables/<field>.<format>` with `document_id`, `row_index`, one typed column per sub-field (same types as ADR 0021). Lineage gains `row_index` and `sub_field` columns (owner's choice): one row for the table overall, then one per cell; both are empty for non-table fields. The manifest lists sub-fields and table files.

## Consequences
- Line items get the same guarantees as scalar fields: code-assigned statuses, provenance per row, edits that are re-checked and logged, and an output filter on sub-fields.
- Per-row quoting depends on the model quoting the row's own line. The prompt asks for it and the number type hint asks for "without any unit after it". In a live Qwen run, this took the sample invoice from 4 invalid quantities (`1.00 kg`) to 16/16 verified cells.
- Table files join to `main` on `document_id`, so the output loads directly into a warehouse.
