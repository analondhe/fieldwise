# 05: Multi-document runs

**What to build:** A user can upload up to 20 PDFs in one run. Documents are processed strictly one at a time, the UI shows "N of M" progress, and a document that fails (corrupt file, API error) is marked `failed` without stopping the rest. The user can see a list of past runs and delete a run, which removes its data and files.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] Upload accepts 1–20 PDFs; more than 20 or non-PDF files are rejected with structured errors
- [ ] Documents are processed sequentially; document states are `pending`, `processing`, `done`, `failed`
- [ ] Run progress (done/total) and per-document errors are returned by the API and shown in the UI
- [ ] A failed document does not stop the run; the run still reaches `ready_for_review`
- [ ] Run list page and API endpoint
- [ ] Deleting a run removes its database rows, uploaded PDFs, and exports
- [ ] API tests cover limits, rejection, failure isolation, sequential order, and deletion
