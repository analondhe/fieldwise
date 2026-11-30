# 05: Multi-document runs

**What to build:** A user can upload up to 20 PDFs in one run. Documents are processed strictly one at a time, the UI shows "N of M" progress, and a document that fails (corrupt file, API error) is marked `failed` without stopping the rest. The user can see a list of past runs and delete a run, which removes its data and files.

**Blocked by:** 01

**Status:** done (2026-11-29)

- [x] Upload accepts 1–20 PDFs; more than 20 or non-PDF files are rejected with structured errors
- [x] Documents are processed sequentially; document states are `pending`, `processing`, `done`, `failed`
- [x] Run progress (done/total) and per-document errors are returned by the API and shown in the UI
- [x] A failed document does not stop the run; the run still reaches `ready_for_review`
- [x] Run list page and API endpoint
- [x] Deleting a run removes its database rows, uploaded PDFs, and exports
- [x] API tests cover limits, rejection, failure isolation, sequential order, and deletion

**Notes (2026-11-29):**
- Upload validation checks every file first and rejects the whole upload if any file is bad, listing each problem (`details`: index, filename, code, message). Nothing is stored for a rejected upload (owner agreed).
- `GET /v1/runs` (newest first, with progress, field count, first filename) and `DELETE /v1/runs/{id}` (204; removes rows, `data/uploads/<run>`, `data/exports/<run>`). A run that is `processing` can't be deleted (409 `run_in_progress`); a queued run can, and is never processed.
- Web: `/runs` list (home page), multi-file dropzone (≤20, duplicates ignored, non-PDFs skipped with a message), delete with confirmation on the list and run pages.
- Tests: `api/tests/test_multi_document.py` (163 tests in total).
