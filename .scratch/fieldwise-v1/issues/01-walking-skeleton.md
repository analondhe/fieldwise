# 01: Walking skeleton — one PDF, text fields, end to end

**What to build:** A user can open the web app, upload a single PDF, define a few text fields (name + description), start a run, and see the extracted values on a basic results page once the run finishes. A developer can do the same through the HTTP API: create a run, poll it, read results. This establishes the monorepo (API service, web app, evals package, docs), Docker Compose, SQLite persistence, the background-task run orchestration, and the model client interface with a Claude implementation (Sonnet 5.5 default, configurable by env var) and a fake implementation for tests.

**Blocked by:** None (can start immediately).

**Status:** done (2026-11-28)

- [x] `docker compose up` starts the API and web app; README documents setup and required env vars
- [x] Creating a run with one PDF and text field definitions returns a run ID immediately
- [x] The run is processed in a background task; polling shows `pending` → `processing` → `ready_for_review`
- [x] Results return one value per defined field for the document
- [x] Any keys the model returns that were not defined are discarded and never persisted
- [x] The web app has a new-run page (upload + text fields) and a results page that polls until ready
- [x] The model provider sits behind a provider-agnostic interface; the Claude implementation sends the PDF natively
- [x] API-level test harness exists using the fake model client and a real PDF; at least one happy-path test passes
- [x] Uploaded PDFs are stored in a git-ignored data directory

**Notes (2026-11-28):**
- New ADRs: [0014](../../../docs/adr/0014-single-worker-thread.md) (single worker thread, refines 0008) and [0015](../../../docs/adr/0015-web-proxies-api.md) (web → API via Next.js rewrite).
- Claude output is constrained with structured outputs, not a forced tool call (unsupported on current models); see the note in ADR 0003.
- `max_files_per_run` is 1; ticket 05 raises it to 20 (the API already takes a list).
- Results carry value/page/source text only; statuses arrive in tickets 02–03.
- Tests: `api/tests/` (24 passing) with the fake model client and `api/tests/fixtures/azure_interior_invoice.pdf` (invoice2data sample, MIT).
