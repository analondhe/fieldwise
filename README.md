# Fieldwise

Extract only the fields you choose from any PDF, with every value verified against the source document, reviewed by you, and exported as JSON, CSV, or Parquet.

> Status: **all v1 tickets (01–11) done**: upload up to 20 PDFs per run, define typed fields with constraints, extract with Claude or Qwen (OpenRouter), see normalized values with code-assigned statuses (`verified` only when the value is quoted from the PDF's own text); fields that aren't verified are retried once, with the reason. Review results in a grid (edit, exclude fields, confirm), then export JSON, CSV, or Parquet; past runs are listed and can be deleted. Table fields (e.g. line items) get per-cell statuses, a row editor, and their own export file. Every extraction is traced in MLflow, and each document's token use and cost are shown. An eval harness measures quality on 10 hand-labeled PDFs ([results](docs/evals.md)). A demo mode replays recorded runs with no model calls; run it locally with Docker Compose (a hosted demo is planned for v2). See the [v1 spec](docs/spec/v1.md) and [tickets](.scratch/fieldwise-v1/issues/).

## Quick start

Requires Docker and a key for one model provider: [Anthropic](https://platform.claude.com/) (Claude, default) or [OpenRouter](https://openrouter.ai/) (open-weight models such as Qwen, [ADR 0018](docs/adr/0018-openrouter-provider-for-open-models.md)).

```bash
cp .env.example .env          # then set your key (and FIELDWISE_MODEL_PROVIDER=openrouter for Qwen)
docker compose up --build
```

- Web app: http://localhost:3000
- API: http://localhost:8000 (OpenAPI docs at http://localhost:8000/docs)
- MLflow traces: http://localhost:5001 (see [Reading traces](#reading-traces))

Uploaded PDFs, the SQLite database, and MLflow's traces live in `./data/` (git-ignored). Stop with `docker compose down`.

### Environment variables

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `FIELDWISE_MODEL_PROVIDER` | no | `anthropic` | `anthropic` (Claude reads the PDF natively) or `openrouter` (pages sent as images) |
| `FIELDWISE_MODEL` | no | `claude-sonnet-5-5` / `qwen/qwen3.8-27b` | Model for the chosen provider |
| `ANTHROPIC_API_KEY` | with `anthropic` | — | Claude API key, read by the Anthropic SDK |
| `OPENROUTER_API_KEY` | with `openrouter` | — | OpenRouter key |
| `FIELDWISE_MAX_IMAGE_PAGES` | no | `30` | Page limit when pages are sent as images |
| `FIELDWISE_OPENROUTER_REASONING_EFFORT` | no | `none` | OpenRouter thinking: `none` = off (cheaper, faster); empty = the model's default; or e.g. `low` |
| `FIELDWISE_DATA_DIR` | no | `data` (`/data` in Docker) | SQLite database and uploaded PDFs |
| `FIELDWISE_MLFLOW_TRACKING_URI` | no | unset (`http://mlflow:5000` in Docker) | MLflow server for traces; tracing is off when unset |
| `FIELDWISE_MLFLOW_EXPERIMENT` | no | `fieldwise` | MLflow experiment that holds the traces |

With OpenRouter, requests only go to providers that enforce the JSON schema and don't store or train on your documents. Model options are compared in the [model research note](docs/research/2026-11-29-pdf-extraction-models.md).

## API

Everything the web app does goes through this public API ([ADR 0001](docs/adr/0001-api-first.md)). Errors are always `{"error": {"code", "message", "details"?}}`.

| Method & path | What it does |
|---|---|
| `POST /v1/runs` | Multipart: `files` (1–20 PDFs, 25 MB each) and `fields` (JSON array of field definitions, below). Returns `202` with the run, state `pending`. If any file is unusable, nothing is uploaded and `details` lists every problem. |
| `GET /v1/runs` | Past runs, newest first, with progress. |
| `DELETE /v1/runs/{id}` | Deletes the run, its results, uploaded PDFs, and exports (`204`). `409 run_in_progress` while it is being processed. |
| `GET /v1/runs/{id}` | State (`pending` → `processing` → `ready_for_review`), progress, per-document state and error. Poll this. |
| `GET /v1/runs/{id}/results` | Per document, one entry per defined field: `value` (normalized), `status`, `status_detail`, `retried`, `edited`, `original_value` (as printed), `page` (where the source text was found), `original_page` (as reported), `source_text`. `409 run_not_ready` until processed. |
| `PATCH /v1/runs/{id}/results` | Review: `{"edits": [{"document_id", "field", "value"}], "fields": {"total": {"included": false}}}`. Edits are re-checked (a valid edit is `unverified` + `edited`); `"revert": true` restores the model's value. All or nothing; only while `ready_for_review`. |
| `POST /v1/runs/{id}/confirm` | Freezes the run (`confirmed`); needs at least one included field. Further changes return `409 run_confirmed`. |
| `GET /v1/runs/{id}/edits` | The edit log: field, model value, what was typed, corrected value. |
| `GET /v1/runs/{id}/export?format=json\|csv\|parquet` | Confirmed runs only. JSON: every value with status and lineage. CSV/Parquet: a zip of `main` (one row per document, clean values), `tables/<field>` (one row per table row, with `document_id` and `row_index`), `lineage` (one row per document × field, plus one per table cell), and `manifest.json`. Only included fields are written ([ADR 0021](docs/adr/0021-export-details.md)). |
| `GET /health` | Liveness. |

**Field definitions:** `name` (letters, digits, underscores), `type`, `description`, `required`, and for `text` / `list_of_text` an optional `pattern` (regular expression, full match) and `allowed_values` (matched ignoring case).

| Type | Normalized value | Example (as printed → value) |
|---|---|---|
| `text` | string, whitespace collapsed | `Azure  Interior` → `"Azure Interior"` |
| `number` | number | `1,000` → `1000`, `15%` → `15` |
| `money` | decimal string | `$1,234.56` → `"1234.56"`, `1.234,56 €` → `"1234.56"` |
| `date` | ISO 8601 date | `March 20, 2023` → `"2023-03-20"` |
| `boolean` | true / false | `Yes`, `☑` → `true` |
| `list_of_text` | array of strings | one item per entry |
| `table` | rows of cells | `sub_fields`: scalar columns (text, number, money, date, boolean), e.g. line items |

**Table fields** ([ADR 0022](docs/adr/0022-table-fields.md)): each row comes with its page and its own line as source text; every cell is type-checked and source-checked against that line, and the table's status is its worst cell (blank optional cells don't count; no rows = `missing`). To edit, `PATCH` the full rows list: `{"field": "line_items", "value": [{"cells": {"quantity": "16"}, "source_row": 0}, …]}`. Unchanged cells keep their status; changed or new ones become `unverified` + edited.

**Statuses** are computed by code ([ADR 0005](docs/adr/0005-deterministic-statuses.md)), in this precedence:
- `missing`: no value.
- `invalid`: can't be read as its type, or fails a constraint. Ambiguous values such as `03/04/2023` or `1,234` are invalid rather than guessed ([ADR 0016](docs/adr/0016-model-copies-raw-code-normalizes.md)).
- `unverified`: valid, but the source check failed: the quoted source text isn't in the PDF's text layer, the value isn't in its source text, or the page is a scan ([ADR 0017](docs/adr/0017-source-check-rules.md)).
- `verified`: valid, the source text is in the PDF, and the value is in the source text.

`status_detail` gives the reason, or notes a page correction. Fields that aren't `verified` after the first call are asked for **once more**, with that reason, and the better answer is kept (`retried: true`, [ADR 0019](docs/adr/0019-retry-with-reasons.md)).

```bash
curl -s -X POST localhost:8000/v1/runs \
  -F "files=@march.pdf;type=application/pdf" -F "files=@april.pdf;type=application/pdf" \
  -F 'fields=[{"name":"invoice_number","type":"text","required":true,"description":"The invoice number"},
              {"name":"total","type":"money","required":true,"description":"Grand total including tax"}]'
# → {"id": "run_…", "state": "pending", ...}
curl -s localhost:8000/v1/runs/run_…            # poll until "ready_for_review"
curl -s localhost:8000/v1/runs/run_…/results
curl -s -X POST localhost:8000/v1/runs/run_…/confirm
curl -s -OJ "localhost:8000/v1/runs/run_…/export?format=parquet"   # → fieldwise_run_…_parquet.zip
```

### Demo mode

Demo mode replays recorded runs of five sample PDFs ([ADR 0025](docs/adr/0025-demo-mode.md)): the model's real answers were recorded once; the checks, review, and exports run live. Uploads are refused, no model is called, and no key is needed. Every page shows a "Demo: recorded runs" banner, and "New run" becomes a sample picker. Try it locally:

```bash
docker compose -f docker-compose.yml -f docker-compose.demo.yml up --build
```

Re-record the samples after changing the prompt or schema format (real model calls, about $0.02 with Qwen): `cd api && uv run fieldwise-demo record`.

### Deploying the demo (planned for v2)

v1 is not hosted: the demo runs locally (above). These steps are kept for when it is. The hosted demo would be the API on [Render](https://render.com) (free plan) and the web app on [Vercel](https://vercel.com), both in demo mode with no model key (ADR 0013, 0025).

1. **API on Render.** In the Render dashboard choose **New → Blueprint**, connect this GitHub repo, and apply `render.yaml`. It builds `api/Dockerfile` with `FIELDWISE_DEMO=1` and no keys. Wait for the deploy, then check `https://<your-service>.onrender.com/v1/demo` returns `"enabled": true`.
2. **Web on Vercel.** **Add New → Project**, import this repo, set **Root Directory** to `web` (framework: Next.js), and add the environment variable `API_URL=https://<your-service>.onrender.com` *before* the first deploy (rewrites are fixed at build time, ADR 0015). Deploy.
3. Open the Vercel URL: the banner should show, and "New run" should offer the samples.

The free Render plan sleeps after 15 minutes idle: the first visit takes about a minute to wake it (the web app keeps retrying meanwhile), and demo runs vanish when it restarts. Never add a model key to the demo services.

### Evals

`uv run fieldwise-eval run` (in `api/`) runs the real pipeline on 10 hand-labeled public or fictional PDFs ([`evals/`](evals/README.md)) and reports strict and fuzzy accuracy, how many wrong values the checks caught, the **confident-wrong** count (wrong but `verified`), cost and latency per document, and the worst fields ([ADR 0024](docs/adr/0024-eval-harness.md)). It makes real model calls (about $0.02 per run with Qwen, thinking off). Results are saved to `evals/results/`; compare runs with `uv run fieldwise-eval compare A.json B.json`.

Latest ([docs/evals.md](docs/evals.md)), Qwen3.8-27B on 156 values:

| | Thinking off (default) | Thinking on |
|---|---|---|
| Accuracy (strict = fuzzy) | 95.5% | 98.7% |
| Wrong values caught by the checks | 7 of 7 | 2 of 2 |
| Confident-wrong | **0** | **0** |
| Cost / latency per document | $0.0017 / 5.5 s | $0.0091 / 12.1 s |

### Reading traces

With Docker Compose, every document extraction is traced in MLflow ([ADR 0023](docs/adr/0023-tracing-and-cost.md)). Open http://localhost:5001, choose the **fieldwise** experiment, then the **Traces** tab. There is one trace per document; search or filter by the `run_id`, `document_id`, or `filename` tags (copy the run ID from the run page). A trace shows:

- `extract_document`: the whole document, with its final statuses, total tokens, and cost.
- `model_call`: the prompt sent and the model's raw JSON answer, with tokens and cost.
- `checks`: one `check <field>` span per field, with what the model returned (value, page, source text) and the status and reason code gave it.
- `retry` (only if a field wasn't verified): `model_call (retry)` with the reasons sent back to the model, its checks, and which fields the retry replaced.

The PDF and page images are not stored in traces. If MLflow is down, extraction carries on without traces.

**Cost** per document (retry included) and per run is returned in `usage` by `GET /v1/runs/{id}` and `/results`, and shown on the run page and the runs list. OpenRouter costs are what OpenRouter reports; Claude costs come from a price table in `api/src/fieldwise/pricing.py`. A model with no known price shows `null` / "—", never a guessed $0.

## Development

```bash
# API (Python 3.12, uv)
cd api
uv sync
uv run pytest                 # API-level tests with the fake model client and a real PDF
uv run ruff check . && uv run ruff format --check .
uv run fieldwise              # http://localhost:8000 (needs a provider key, see above; untraced)

# Web (Node 24+)
cd web
npm install
API_URL=http://localhost:8000 npm run dev    # http://localhost:3000
```

Tests drive the HTTP API only; the model client is the single substitution point ([ADR 0011](docs/adr/0011-testing-and-evals.md)). Test PDFs are fictional: a sample invoice from [invoice2data](https://github.com/invoice-x/invoice2data) (MIT), a generated German 2-page invoice, and a rendered "scan"; see `api/tests/fixtures/README.md`.

## Why

AI extraction tools return values you can't easily trust, dump everything on the page, and give no record of where a value came from. Fieldwise is built around three ideas:

1. **You pick the fields.** Define name, type, and a plain-language description; the agent extracts only those.
2. **Every value is checked by code, not by the model's own confidence.** The model must quote its source text; Fieldwise verifies that text exists in the PDF and that the value matches its type. Each field gets a status: `verified`, `unverified`, `invalid`, or `missing`.
3. **Nothing leaves without your approval.** Review results in a grid, edit values, drop fields, confirm, then export. A code-enforced output filter guarantees only confirmed fields are written.

## How it works

```
upload PDFs (≤20) ──► define fields ──► for each document, one at a time:
    Claude reads the PDF → extracts selected fields with page + source text
    local text layer → source check;  type/constraint checks
    one retry for fields that aren't verified
──► review grid (edit, exclude fields) ──► confirm ──► output filter
──► JSON (with lineage) | CSV / Parquet (clean values + lineage file + table files)
```

## Stack

| Layer | Choice |
|---|---|
| API | Python 3.12, FastAPI, uv |
| Model | Claude (Sonnet 5.5 default) or open-weight models via OpenRouter (Qwen3.8-27B default), behind a provider-agnostic interface |
| PDF text layer | pdfplumber |
| Storage | SQLite + local data directory |
| Web | Next.js, TypeScript, Tailwind, shadcn/ui, TanStack Table |
| Tracing | MLflow (traces per document, tokens and cost) |
| Exports | JSON, CSV, Parquet (pyarrow) |
| Run locally | Docker Compose |

## Repository layout

| Path | Contents |
|---|---|
| `api/` | FastAPI service: `src/fieldwise/` (routes, field definitions, model client, worker, SQLite, eval harness, demo replay), `tests/`, `demo/` (recordings and sample PDFs) |
| `web/` | Next.js app: runs list, new-run screen (multi-PDF upload + field builder), run screen with review grid |
| `docker-compose.yml` | Local stack: API + web + MLflow (`docker-compose.demo.yml`: demo mode) |
| `render.yaml` | Render Blueprint for the hosted demo API |
| `evals/` | Eval set: hand-labeled PDFs, `golden.yaml`, committed results (harness code in `api/src/fieldwise/evals/`) |
| `docs/spec/` | Product spec |
| `docs/adr/` | Architecture decision records |
| `docs/GLOSSARY.md` | Domain vocabulary |
| `.scratch/fieldwise-v1/issues/` | Implementation tickets, in dependency order |

## Documentation

- [v1 spec](docs/spec/v1.md): problem, user stories, implementation and testing decisions, out of scope
- [Glossary](docs/GLOSSARY.md)
- Decision records:
  - [0001 API-first](docs/adr/0001-api-first.md)
  - [0002 Any-document scope with custom fields](docs/adr/0002-any-document-custom-fields.md)
  - [0003 Claude behind a provider interface](docs/adr/0003-claude-behind-provider-interface.md)
  - [0004 Native PDF + local text layer](docs/adr/0004-native-pdf-plus-local-text-layer.md)
  - [0005 Deterministic statuses](docs/adr/0005-deterministic-statuses.md)
  - [0006 Output filter allowlist](docs/adr/0006-output-filter-allowlist.md)
  - [0007 SQLite and local storage](docs/adr/0007-sqlite-and-local-storage.md)
  - [0008 Sequential background processing](docs/adr/0008-sequential-background-processing.md)
  - [0009 Export formats and lineage](docs/adr/0009-export-formats-and-lineage.md)
  - [0010 Next.js frontend](docs/adr/0010-nextjs-frontend.md)
  - [0011 Testing seams and evals](docs/adr/0011-testing-and-evals.md)
  - [0012 MLflow tracing](docs/adr/0012-mlflow-tracing.md)
  - [0013 Demo replays recorded runs](docs/adr/0013-demo-replays-recorded-runs.md)
  - [0014 Single worker thread](docs/adr/0014-single-worker-thread.md)
  - [0015 Web reaches the API through a Next.js rewrite](docs/adr/0015-web-proxies-api.md)
  - [0016 The model copies values as printed; code normalizes](docs/adr/0016-model-copies-raw-code-normalizes.md)
  - [0017 Source check rules](docs/adr/0017-source-check-rules.md)
  - [0018 OpenRouter provider for open models](docs/adr/0018-openrouter-provider-for-open-models.md)
  - [0019 Retry with reasons](docs/adr/0019-retry-with-reasons.md)
  - [0020 Review: edits, selection, confirm](docs/adr/0020-review-edits-selection-confirm.md)
  - [0021 Export details](docs/adr/0021-export-details.md)
  - [0022 Table fields](docs/adr/0022-table-fields.md)
  - [0023 Tracing contents and cost tracking](docs/adr/0023-tracing-and-cost.md)
  - [0024 Eval harness and golden set](docs/adr/0024-eval-harness.md)
  - [0025 Demo mode replays recorded model answers](docs/adr/0025-demo-mode.md)
- [Eval results](docs/evals.md) and the [eval set](evals/README.md)
- Research: [Open-weight and OpenRouter models for PDF extraction](docs/research/2026-11-29-pdf-extraction-models.md)

## Roadmap

**v1 tickets** (see `.scratch/fieldwise-v1/issues/`):

| # | Ticket | Blocked by | Status |
|---|---|---|---|
| 01 | Walking skeleton: one PDF, text fields, end to end | — | done |
| 02 | Field definition builder and scalar types | 01 | done |
| 03 | Source check and lineage | 02 | done |
| 04 | Single automatic retry | 03 | done |
| 05 | Multi-document runs | 01 | done |
| 06 | Review grid and confirmation | 03, 05 | done |
| 07 | Exports and output filter | 06 | done |
| 08 | Table field type | 07 | done |
| 09 | MLflow tracing and cost | 01 | done |
| 10 | Eval harness | 04, 08, 09 | done |
| 11 | Demo mode and deployment | 07, 10 | done (hosting deferred to v2) |

**v2:** a hosted demo (Vercel + Render, config ready), agent-suggested fields, saved templates, exceptions-only batch review, Postgres, click-to-source highlighting, relevant-page routing, cross-field rules, OpenTelemetry export, retention policies, invoice reconciliation.

## License

[MIT](LICENSE)
