# 0023: Tracing contents and cost tracking

Date: 2026-11-30 · Status: accepted · Refines: [0012](0012-mlflow-tracing.md)

## Context
Ticket 09 traces every document extraction in MLflow and records what each extraction cost. Building it needed choices about where cost comes from, what a trace may contain, how tracing is switched on, and what happens when MLflow is down.

## Decision
- **Cost source (owner's choice).** OpenRouter reports what each call cost (`usage.cost`), so that is used as is: it is what the owner is billed. Claude calls are priced from a small table in code (`api/src/fieldwise/pricing.py`, USD per million tokens, matched by model ID prefix), including Claude Haiku 5.5's higher rate card for prompts over 100K tokens. A model with no known price gets cost **`null`, never a guessed 0**, and any total that includes it is `null` too.
- **Stored and returned.** A document's tokens and cost are the sum over its model calls, the retry included, and are stored on the document (`documents.cost_usd`, migration 6). `GET /v1/runs/{id}` and `/results` return `usage` per document (`model`, `input_tokens`, `output_tokens`, `cost_usd`) and a run `usage` total over finished documents; the runs list returns the run's `cost_usd`. Failed documents count nothing, because what a failed call cost is not reported back. The web app shows the cost per document and per run (owner's choice).
- **What a trace contains (owner's choice).** One trace per document, tagged with `run_id`, `document_id`, and `filename`:
  - `extract_document`: inputs (IDs, file name, PDF size, field names); outputs (statuses, retried fields, tokens, cost).
  - `text_layer`: page count.
  - `model_call` and `model_call (retry)` (LLM spans): the prompt text with any retry hints, the model's **raw** answer (before the output filter), the model, token usage, and cost.
  - `checks` / `checks (retry)` with one `check <field>` span per field: what the model returned, and the status, detail, normalized value, and page.
  - `retry`: which fields were asked for again, and which ones the retry replaced.

  The PDF and page images are never put in a trace; a trace stays small and still explains every value. A trace is a debugging record, not an output, so the raw model answer in it does not bypass the output filter (ADR 0006), which governs stored values and exports.
- **Cost on spans.** LLM spans set MLflow's `mlflow.llm.cost` attribute explicitly, `null` when unknown, so MLflow never substitutes its own price estimate. MLflow then shows the same tokens and cost per trace as the API.
- **Switch (owner's choice).** Tracing is on when `FIELDWISE_MLFLOW_TRACKING_URI` is set (Docker Compose sets `http://mlflow:5000`) and off otherwise: tests, demo mode, and a bare `uv run` need no setting. The experiment is `FIELDWISE_MLFLOW_EXPERIMENT` (default `fieldwise`).
- **Never break extraction.** If MLflow can't be reached, the document is processed untraced and a warning is logged; setup is tried again a minute later. MLflow retries HTTP calls for minutes by default, which would stall the worker thread (ADR 0014), so the API caps it at 1 retry and a 5 s timeout. Spans are exported on MLflow's own background thread.
- **Packages.** The API depends on the lightweight `mlflow-tracing` package; the full `mlflow` is a dev dependency only, so a test can write traces to a temporary SQLite store and read them back. The server runs from the official `ghcr.io/mlflow/mlflow` image, published on host port 5001 because macOS uses 5000 for AirPlay.

## Consequences
- Any extraction can be debugged from its trace: what was asked, what the model answered, why each check passed or failed, and what the retry changed.
- Cost is honest: provider-billed where available, a known price otherwise, and visibly unknown when neither.
- The Claude price table must be updated when prices change or new models are used; until then such a model shows no cost rather than a wrong one.
- Traces include document text quoted by the model (source text, values). The MLflow server keeps them under `data/mlflow`, which is local and git-ignored, like the uploads.
