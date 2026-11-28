# 06: Review grid and confirmation

**What to build:** After a run is ready, the user reviews all documents in a grid (rows = documents, columns = fields) with cells colored by status. They can filter to flagged cells only, open a cell's detail (page + source text), edit values inline (re-validated, marked as edited), include/exclude whole fields, and confirm the run, which freezes it.

**Blocked by:** 03, 05

**Status:** ready-for-agent

- [ ] Grid built with TanStack Table, status-colored cells, flagged-only filter
- [ ] Cell detail panel shows value, status, page, source text, edited/retried flags
- [ ] Inline edits are re-validated with type/constraint checks; edited cells are flagged; original model value is kept
- [ ] Field include/exclude toggles per column
- [ ] Edits and selections are only accepted while the run is `ready_for_review`
- [ ] Confirm transitions the run to `confirmed`; further edits are rejected
- [ ] Edits are stored as (field, model value, corrected value) for future eval use
- [ ] API tests cover edit re-validation, edited flag, selection, confirm guards, and edits after confirm being rejected
