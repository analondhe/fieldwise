# 09: MLflow tracing and cost tracking

**What to build:** Every document extraction is traced in MLflow: model calls, retries, and checks, with token usage and computed cost. The builder can open MLflow and inspect any document's extraction. Cost per document is persisted and visible in run results.

**Blocked by:** 01

**Status:** done

- [x] MLflow runs as a service in Docker Compose
- [x] Spans for document extraction, each model call (including retry), and checks
- [x] Input/output tokens and cost recorded per call and per document
- [x] Cost per document stored and returned in results
- [x] Tracing can be disabled by configuration (used in tests and demo mode)
- [x] README explains how to open and read traces

**Notes (2026-11-30):**
- Owner's choices, recorded in [ADR 0023](../../../docs/adr/0023-tracing-and-cost.md): OpenRouter's reported cost, a Claude price table otherwise (`api/src/fieldwise/pricing.py`), unknown price = `null`, never 0; traces hold prompts, raw answers, and check results but no PDF or page images; cost per document and per run in the UI; tracing on when `FIELDWISE_MLFLOW_TRACKING_URI` is set.
- Spans: `extract_document` → `text_layer`, `model_call`, `checks` → `check <field>`, then `retry` → `model_call (retry)`, `checks (retry)` (`api/src/fieldwise/tracing.py`, `pipeline.py`). LLM spans set `mlflow.chat.tokenUsage` and `mlflow.llm.cost`, so MLflow totals match the API.
- MLflow retries HTTP calls for minutes by default; with the server down, `set_experiment` hung the worker. The API now caps retries (1) and timeout (5 s), skips tracing when setup fails, and tries again after a minute.
- Docker Compose: `mlflow` service (`ghcr.io/mlflow/mlflow:v3.18.0`, SQLite store under `data/mlflow`), on host port 5001 because macOS uses 5000 for AirPlay; `--allowed-hosts` lists `mlflow:5000` for the API.
- Migration 6: `documents.cost_usd`. `usage` in run and results views; `cost_usd` in the runs list. Web: run total in the run header, per-document cost in the progress list and the grid, a Cost column in the runs list.
- Live check (Qwen via OpenRouter, sample invoice): 5,227 input + 228 output tokens over two calls (the date was retried), $0.00073 as reported by OpenRouter; the MLflow trace showed the same totals and the full span tree.
- Tests: `api/tests/test_cost_and_tracing.py` (tokens and cost per document and run, retry counted, failed documents skipped, unknown price → null, span tree via a temporary SQLite MLflow store, no PDF content in traces, extraction with MLflow unreachable). 247 tests in total.
