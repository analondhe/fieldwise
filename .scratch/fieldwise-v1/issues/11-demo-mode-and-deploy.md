# 11: Demo mode and deployment

**What to build:** A recruiter can open a hosted demo, pick a preloaded sample PDF, and walk through a recorded run: field setup, review grid, and exports, with a clear "recorded run" banner. The demo makes no live model calls. The web app deploys to Vercel and the API to Render or Fly.io.

**Blocked by:** 07, 10

**Status:** done (hosting deferred to v2)

- [x] Demo mode flag serves recorded runs for sample PDFs from the eval set
- [x] "Recorded run" banner shown; upload and live extraction disabled
- [x] No model API key required or used in demo mode
- [x] Deployment configuration for Vercel (web) and Render/Fly.io (API)
- [ ] README links to the live demo and documents how to deploy (deploy steps documented; owner deferred hosting to v2 on 2026-12-01, so there is no live link in v1)

**Notes (2026-12-01):**
- Owner's choices, recorded in [ADR 0025](../../../docs/adr/0025-demo-mode.md): replay the model's recorded answers (each viewer gets their own run; checks, review, export run live), preset fields that viewers can leave out but not add, API on Render's free plan, web on Vercel; configuration only: the owner deploys.
- Recordings: `uv run fieldwise-demo record` ran Qwen3.8-27B (thinking off) on five eval documents (sample invoice, German invoice, bank statement, lease, NIST certificate): about $0.02. Saved in `api/demo/recordings/`, PDFs in `api/demo/samples/` (in the API image).
- API (`api/src/fieldwise/demo.py`, `routes.py`): `FIELDWISE_DEMO=1`; `GET /v1/demo`, `POST /v1/demo/runs`, `GET /v1/demo/samples/{id}/pdf`; uploads `403 demo_mode`; demo runs pruned after 24 h or beyond 100.
- Web: the app asks `GET /v1/demo` (runtime, not a build flag: one switch); "Demo: recorded runs" banner on every page; sample picker with field checklist (`components/demo-run-form.tsx`); keeps retrying while a sleeping host wakes.
- Deploy: `render.yaml` (Docker, free plan, `PORT=8000`, data in `/tmp`, no keys); Vercel steps in the README (`web` root, `API_URL` before the first build). Local check: `docker-compose.demo.yml` blanks both keys; checked in the browser (banner, sample picker, leaving a field out, NIST run verified, mobile width) and uploads refused with 403.
- Tests: `api/tests/test_demo.py` (samples listed, off by default, uploads refused, replay with recorded cost, every sample replays, fields left out, unknown fields and samples, review/confirm/export, sample PDF, pruning). 263 tests in total.
