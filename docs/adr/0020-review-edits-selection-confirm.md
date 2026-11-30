# 0020: Review — edits, field selection, and confirmation

Date: 2026-11-29 · Status: accepted · Builds on: [0005](0005-deterministic-statuses.md), [0006](0006-output-filter-allowlist.md), [0016](0016-model-copies-raw-code-normalizes.md)

## Context
After extraction the user reviews a run: corrects values, drops fields they don't need, and confirms. The spec says edits are re-validated with the type check, flagged `edited`, the source check is not re-run, and edits are kept as (field, model value, corrected value) for future evals. What status a corrected value gets was open.

## Decision
- **Edit status (owner's choice).** An edit runs the type check on what the user typed (any format the type check accepts, e.g. `03/20/2023` or `2023-03-20`). Empty → `missing`; fails type/constraints → `invalid` (with the reason); otherwise **`unverified` with `edited: true`** and the detail "Edited by a reviewer; not checked against the document." `verified` keeps meaning "found in the PDF by code".
- **Review UI.** A cell *needs attention* if it is `invalid`, or not `verified` and not edited. Edited cells count as reviewed.
- **Lineage is kept.** The model's original value, page and source text are never overwritten. The model's normalized value and status are snapshotted at extraction, so an edit can be **reverted**.
- **Edit log.** Every edit (and revert) is appended to an `edits` table: document, field, original model value, what the user typed, the normalized result, its status, and time. `GET /v1/runs/{id}/edits` returns it (input for growing the eval set).
- **Field selection.** Every field starts included; the user can exclude whole fields. Selection is stored per run and enforced later by the output filter (ticket 07).
- **One endpoint for changes.** `PATCH /v1/runs/{id}/results` takes `edits` and `fields` (selection); all changes are validated first and applied atomically, or none are.
- **Confirmation.** `POST /v1/runs/{id}/confirm` moves `ready_for_review` → `confirmed` and records the time. It requires at least one included field. Flagged values may be confirmed (their status goes to lineage). After confirmation, edits and selection changes are rejected (`409 run_confirmed`). State checks and writes happen in one transaction.
- Edits to a failed document are rejected; it has no values.

## Consequences
- Quality metrics (verified, confident-wrong) are unaffected by human edits; the edit log measures how much correction was needed.
- Exports (ticket 07) can rely on: confirmed run, included fields, and per-value `edited` + status for lineage.
