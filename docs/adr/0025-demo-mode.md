# 0025: Demo mode replays recorded model answers

Date: 2026-12-01 · Status: accepted · Refines: [0013](0013-demo-replays-recorded-runs.md)

## Context
ADR 0013 decided that the hosted demo runs recorded runs of sample PDFs, with a "recorded run" banner, uploads disabled, and no model key. Building it needed choices about what exactly is recorded and replayed, what viewers can change, how the web app knows it is in demo mode, and where it is hosted.

## Decision
- **Replay the model's answers, not finished runs (owner's choice).** A recording (`api/demo/recordings/<sample>.json`) holds what the real model answered for one sample PDF: its first answer and its retry answer, unfiltered, with tokens and cost per call, the field definitions, and the model and date. `uv run fieldwise-demo record` makes the recordings with the configured model (Qwen3.8-27B, thinking off, 2026-12-01). In demo mode a replay model client returns the recorded answer instead of calling a model, so the output filter, checks, retry choice, review, confirm, and export all run for real. Each viewer starts their own run, so viewers never see each other's edits.
- **Samples.** Five documents from the eval set (ADR 0024): the sample invoice, the German 2-page invoice, the bank statement, the 2-page lease, and the NIST certificate; all public domain or fictional. The PDFs are copied to `api/demo/samples/` so the API image contains everything it needs.
- **Fields (owner's choice).** A demo run uses the sample's recorded fields. Viewers can leave fields out (the output filter then drops them from the recorded answer) but can't add or change fields, which have no recorded answer.
- **API.** `FIELDWISE_DEMO=1` turns demo mode on. `POST /v1/runs` (upload) answers `403 demo_mode`. `GET /v1/demo` lists the samples (or `{"enabled": false}` outside demo mode), `POST /v1/demo/runs` (`{"sample", "fields"}`) starts a run, and `GET /v1/demo/samples/{id}/pdf` shows the PDF. Every other endpoint works as usual. Starting a demo run first deletes demo runs older than 24 hours and the oldest beyond 100, so the free host's storage stays small. Demo mode builds no real model client, so no key is read or needed; tracing stays off (no tracking URI).
- **Web.** The web app asks the API (`GET /v1/demo`) instead of using its own build-time flag, as the spec first said: one switch, and the two can't disagree. In demo mode every page shows a "Demo: recorded runs" banner, and "New run" becomes a sample picker with a field checklist. If the API can't be reached, the web app keeps asking instead of assuming demo mode is off, because a sleeping free host takes about a minute to wake.
- **Hosting (owner's choice).** API on Render's free plan from `render.yaml` (Docker, demo mode, no keys, data in `/tmp`); web on Vercel with `API_URL` pointing at the Render URL (ADR 0015). The owner creates the accounts and deploys; this repo only holds the configuration and the steps (README).

## Consequences
- The demo costs nothing to run and can't be used to make model calls, but it shows the real checks, statuses, review, and exports.
- Recorded answers go stale when the prompt or schema format changes; re-record with `fieldwise-demo record` (about $0.02 with Qwen). The replay keys on file name and on whether the call is a retry.
- **Update 2026-12-01 (owner's choice):** v1 is not hosted. The demo runs locally with `docker compose -f docker-compose.yml -f docker-compose.demo.yml up`; a hosted demo is deferred to v2. `render.yaml` and the README's deploy steps stay for then.
- On Render's free plan the API sleeps after 15 minutes idle; the first visitor waits about a minute, and demo runs disappear when it restarts.
