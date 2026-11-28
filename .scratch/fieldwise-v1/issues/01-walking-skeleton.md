# 01: Walking skeleton — one PDF, text fields, end to end

**What to build:** A user can open the web app, upload a single PDF, define a few text fields (name + description), start a run, and see the extracted values on a basic results page once the run finishes. A developer can do the same through the HTTP API: create a run, poll it, read results. This establishes the monorepo (API service, web app, evals package, docs), Docker Compose, SQLite persistence, the background-task run orchestration, and the model client interface with a Claude implementation (Sonnet 5.5 default, configurable by env var) and a fake implementation for tests.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [ ] `docker compose up` starts the API and web app; README documents setup and required env vars
- [ ] Creating a run with one PDF and text field definitions returns a run ID immediately
- [ ] The run is processed in a background task; polling shows `pending` → `processing` → `ready_for_review`
- [ ] Results return one value per defined field for the document
- [ ] Any keys the model returns that were not defined are discarded and never persisted
- [ ] The web app has a new-run page (upload + text fields) and a results page that polls until ready
- [ ] The model provider sits behind a provider-agnostic interface; the Claude implementation sends the PDF natively
- [ ] API-level test harness exists using the fake model client and a real PDF; at least one happy-path test passes
- [ ] Uploaded PDFs are stored in a git-ignored data directory
