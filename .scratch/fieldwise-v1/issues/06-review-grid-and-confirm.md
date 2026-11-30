# 06: Review grid and confirmation

**What to build:** After a run is ready, the user reviews all documents in a grid (rows = documents, columns = fields) with cells colored by status. They can filter to flagged cells only, open a cell's detail (page + source text), edit values inline (re-validated, marked as edited), include/exclude whole fields, and confirm the run, which freezes it.

**Blocked by:** 03, 05

**Status:** done (2026-11-29)

- [x] Grid built with TanStack Table, status-colored cells, flagged-only filter
- [x] Cell detail panel shows value, status, page, source text, edited/retried flags
- [x] Inline edits are re-validated with type/constraint checks; edited cells are flagged; original model value is kept
- [x] Field include/exclude toggles per column
- [x] Edits and selections are only accepted while the run is `ready_for_review`
- [x] Confirm transitions the run to `confirmed`; further edits are rejected
- [x] Edits are stored as (field, model value, corrected value) for future eval use
- [x] API tests cover edit re-validation, edited flag, selection, confirm guards, and edits after confirm being rejected

**Notes (2026-11-29):**
- Owner decision ([ADR 0020](../../../docs/adr/0020-review-edits-selection-confirm.md)): a valid edit is `unverified` + `edited` ("Edited by a reviewer; not checked against the document"); invalid/empty edits become `invalid`/`missing`. The UI counts edited cells as reviewed ("needs attention" = invalid, or not verified and not edited).
- API: `PATCH /v1/runs/{id}/results` (`edits` incl. `revert`, `fields` selection; validated and applied atomically), `POST /v1/runs/{id}/confirm` (needs ≥1 included field; flagged values allowed), `GET /v1/runs/{id}/edits` (edit log). Errors: `invalid_review_changes`, `run_not_ready`, `run_confirmed`, `run_already_confirmed`, `no_fields_selected`.
- Model value/status are snapshotted at extraction so edits can be reverted; lineage (original value, page, source text) is never overwritten. Migration 4.
- Web: TanStack Table v9 grid (`components/review-grid.tsx`), status-colored cells, needs-attention filter, column include checkboxes, cell detail sheet with edit/revert (`components/cell-detail-sheet.tsx`), confirm dialog with a summary.
- Table-field rows (story 32) come with ticket 08.
- Tests: `api/tests/test_review.py` (184 tests in total).
