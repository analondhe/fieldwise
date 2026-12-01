# Handoff — Fieldwise

Last updated: 2026-11-30 (after ticket 08). Read this first in a new session, then follow the links.

## What Fieldwise is

A PDF extraction agent where the **user picks the fields**. Upload up to 20 PDFs, define fields (name, type, description, constraints), and Claude extracts only those fields. Every value comes with its page and verbatim source text; **code** (not the model) checks it and assigns a status: `verified`, `unverified`, `invalid`, or `missing`. The user reviews results in a grid, edits values, drops fields, confirms, and exports JSON / CSV / Parquet. A code-enforced output filter guarantees only confirmed fields are exported.

**Goal:** look like a real product, combine agent work with data engineering, and report measured quality (field accuracy, source-check catch rate, confident-wrong count, cost per document).

## Current state

- **Design: complete. All v1 tickets (01–11) done (2026-11-28 to 12-01).** Upload up to 20 PDFs + typed fields (with required/pattern/allowed values) → extraction (Claude, or Qwen via OpenRouter) in a background worker → checks → one retry with reasons for non-verified fields → normalized values with all four statuses; review grid (edit/revert, field selection, confirm); JSON/CSV/Parquet exports with lineage; runs list and delete; table fields (line items) with per-cell statuses, a row editor, and per-table export files; an MLflow trace per document (Docker Compose, http://localhost:5001) and tokens + cost per document and run; an eval harness (`uv run fieldwise-eval`) on 10 hand-labeled PDFs with committed results (`docs/evals.md`); demo mode (`FIELDWISE_DEMO=1`) replaying recorded model answers for five samples, with `render.yaml` and Vercel steps. **Not hosted**: owner's choice (2026-12-01): v1's demo runs locally with `docker-compose.demo.yml`; a hosted demo is a v2 item (config ready).
- Repo: `github.com/analondhe/fieldwise` (public since 2026-11-30, MIT licence). Branch `main`.

### What exists (tickets 01–08)
- `api/` — FastAPI + uv. `create_app(settings, model_client)` in `app.py`; routes in `routes.py` (`POST/GET /v1/runs`, `GET/DELETE /v1/runs/{id}`, `GET/PATCH /v1/runs/{id}/results`, `POST /v1/runs/{id}/confirm`, `GET /v1/runs/{id}/edits`, `GET /v1/runs/{id}/export`, `/health`); `exports.py` (output filter `exported_fields` + JSON/CSV/Parquet writers, ADR 0021); `review.py` (validates and checks review changes, ADR 0020); `tables.py` (table fields, ADR 0022: per-cell checks, table status, row edits); `fields.py` (field definitions + constraint validation, runtime schema, output filter `RuntimeSchema.parse`); `checks.py` (`check_value` = type check, ADR 0016, then source check, ADR 0017; `TextLayer`); `pdf.py` (`text_layer` via pdfplumber); `model_client/` (`base.py` interface, `prompt.py` shared instructions, `claude.py`, `openrouter.py`, `fake.py`; `app.build_model_client` picks by setting); `worker.py` (single worker thread, ADR 0014); `db.py` (SQLite schema + queries); `storage.py`, `pipeline.py` (first call → checks → one retry with hints → keep better status → persist).
- `api/tests/` — 240 API-level tests (`test_field_types.py`: types/constraints; `test_source_check.py`: verified/unverified/wrong page/scans/precedence; `test_retry.py`: retry paths and hints; `test_multi_document.py`: limits, order, failure isolation, run list, deletion; `test_review.py`: edits, revert, selection, confirm guards, edit log; `test_exports.py`: file contents, Parquet types, output filter, no model calls; `test_tables.py`: table definitions, cell statuses, table retry, row edits, table export files). Fixtures (3 real PDFs incl. a 2-page and a scanned one) are described in `tests/fixtures/README.md`. with `FakeModelClient` (scripted by filename; `hold()`/`release()` to observe processing) and a real invoice PDF fixture. Run `cd api && uv run pytest`.
- `web/` — Next.js 16 App Router, shadcn/ui (`base-nova` style, Base UI primitives — use the `render` prop, not `asChild`). Screens: `/runs` (list + delete; home redirects here), `/runs/new` (multi-PDF dropzone in `components/pdf-dropzone.tsx`, field builder in `components/field-builder.tsx`: types, required, constraints, drag/keyboard/menu reorder), `/runs/[id]` (review grid in `components/review-grid.tsx` on TanStack Table v9 — `useTable`/`tableFeatures`/`createColumnHelper`, not v8's `useReactTable`; cell detail in `components/cell-detail-sheet.tsx`, which becomes a row editor for tables via `components/table-rows-editor.tsx`; helpers in `lib/review.ts`). Browser calls `/api/*`, rewritten to `API_URL` (ADR 0015).
- `docker-compose.yml` — `api` (port 8000, `./data` mounted at `/data`) + `web` (port 3000). `.env.example` lists env vars.

### Gotchas learned so far
- Current Claude models reject forced `tool_choice`; the Claude client uses structured outputs (`output_config.format`). Refusal fallback (`fallbacks: "default"`, beta header) is on for Sonnet/Opus/Fable models.
- Anthropic Python SDK is 2.x and uses `httpx2` (custom `http_client` must be an `httpx2.Client`).
- Next.js 16 with `cacheComponents`: client hooks like `useParams` must sit under `<Suspense>`. Read `web/node_modules/next/dist/docs/` before using Next APIs (see `web/AGENTS.md`).
- Next rewrites are fixed at build time with `output: "standalone"` → `API_URL` is a Docker build arg.
- Limits: 20 PDFs per run, 25 MB each (`config.py`; mirrored in `web/src/lib/api.ts`). Exports will live in `data/exports/<run_id>/` (deletion already removes it).
- Next.js `cacheComponents` keeps the previous route mounted but hidden; in Playwright, scope locators to the visible page.
- Schema changes go in `db.py` `MIGRATIONS` (applied in order, tracked by `PRAGMA user_version`); never edit the baseline `SCHEMA`.
- `verified` requires the source text in the PDF **and** the value inside the source text (owner's choice, ADR 0017). Results' `page` is where the text was found; `original_page` is the model's.
- Retry (ADR 0019): hints are code-generated; the fake takes several responses per document (`fake.script(name, first, retry)`). Prompt rule that matters for image-reading models: quote from a single line (labels above values are not adjacent in the text layer).
- Owner chose "model copies raw, code parses" (ADR 0016): ambiguous dates/amounts are `invalid`. If that proves too strict, the ADR suggests a per-field format hint — ask the owner first.
- dnd-kit was skipped (unmaintained since 2024); reorder is native drag + keyboard + menu.
- **OpenRouter + Qwen3.8-27B ran live on 2026-11-29** (sample invoice, 6 fields): all 6 values correct; 3 verified, 3 unverified because the PDF text layer puts labels and values on separate lines (quote "Invoice Date: 03/20/2023" isn't contiguous text) and the product quote joined separate table lines. No confident-wrong. 17 s, 2,550 in / 3,376 out tokens (~$0.007; mostly Qwen reasoning tokens). The owner's key is in the git-ignored `.env` (mode 600). The Claude path has still not run live (no Anthropic key).
- OpenRouter client: pages rendered locally (pypdfium2, 150 dpi JPEG, max 30 pages), `response_format` strict schema, provider prefs `require_parameters` + `data_collection: deny`. 404 from OpenRouter usually means no provider meets those prefs.
- Table fields (ADR 0022): the model quotes each row's own line; cells are checked against it. Qwen copied quantities with their units (`1.00 kg`) until the number type hint said "without any unit after it"; after that, both sample invoices had every cell verified.
- Research note on model options: `docs/research/2026-11-29-pdf-extraction-models.md`.

## Where everything is

| Doc | Purpose |
|---|---|
| `docs/spec/v1.md` | Full spec: problem, 64 user stories, implementation & testing decisions, out of scope. **Source of truth.** |
| `docs/adr/0001`–`0022` | One decision record per design choice, with reasoning. Respect them. |
| `docs/GLOSSARY.md` | Domain vocabulary. Use these terms in code, tests, docs. |
| `.scratch/fieldwise-v1/issues/01`–`11` | Implementation tickets (vertical slices), each with "Blocked by" and acceptance criteria. This is the issue tracker (local files). |
| `README.md` | Overview, stack, roadmap table. |
| `CLAUDE.md` | Working rules for agents in this repo. |

## Decisions already made (don't reopen without the owner)

- **Customers:** AP/operations teams (UI) and developers (API). API-first; the web app uses only the public API.
- **Scope:** any PDF, user-defined fields. No invoice-specific/cross-field validation in v1.
- **Field types:** text, number, money, date, boolean, list of text, table (scalar sub-fields only).
- **Extraction:** send PDF natively to Claude; pdfplumber extracts text locally only for the source check.
- **Model:** behind a small provider-agnostic interface. Anthropic (default `claude-sonnet-5-5`) or, since ADR 0018, OpenRouter for open-weight models (default `qwen/qwen3.8-27b`; pages sent as images). Chosen by `FIELDWISE_MODEL_PROVIDER`. The owner has an OpenRouter key and plans to use Qwen.
- **Statuses:** deterministic, precedence `missing` → `invalid` → `unverified` → `verified`. No model self-reported confidence. One retry for non-verified fields, asking only for those fields.
- **Processing:** background task, **one document at a time** (owner's explicit choice), client polls for progress.
- **Storage:** SQLite + git-ignored `data/` directory. Postgres is v2.
- **Exports:** JSON with lineage; CSV/Parquet = clean main file + separate lineage file + one file per table field (zip). Parquet typed.
- **Frontend:** Next.js App Router + TypeScript + Tailwind + shadcn/ui + TanStack Table. **Not Streamlit** — owner wants a real UI, same stack as their earlier Data Onboarding Agent.
- **Backend:** Python 3.12, FastAPI, uv. Docker Compose for local. Single user, no auth.
- **Tracing:** MLflow, one trace per document; cost from OpenRouter's report or a Claude price table, `null` if unknown ([ADR 0023](adr/0023-tracing-and-cost.md)). OTel exporter is v2.
- **Testing:** primary seam = HTTP API with a fake model client; real PDFs. UI not auto-tested in v1.
- **Evals:** 10 hand-labeled public-domain or fictional PDFs (`evals/`), `uv run fieldwise-eval run|compare`; strict + fuzzy (~90%) text match; tables per cell; catch rate and confident-wrong; results committed ([ADR 0024](adr/0024-eval-harness.md), [results](evals.md)). Qwen only (owner's choice): thinking off vs on, not Sonnet vs Haiku.
- **Demo:** replays recorded model answers per sample (`api/demo/`, `fieldwise-demo record`); checks/review/export live; uploads refused; web asks `GET /v1/demo`. Web on Vercel, API on Render free plan ([ADR 0025](adr/0025-demo-mode.md)).

## Ticket order

```
01 walking skeleton
├── 02 field builder & scalar types → 03 source check & lineage → 04 single retry
├── 05 multi-document runs
└── 09 MLflow tracing
03 + 05 → 06 review grid & confirm → 07 exports & output filter → 08 table fields
04 + 08 + 09 → 10 eval harness
07 + 10 → 11 demo mode & deploy
```

**Next step:** v1 is built. Open items for the owner: (1) a hosted demo is deferred to v2 (Vercel + Render config and steps are ready; the Vercel CLI is installed and logged in on the owner's machine, no Render key yet); (2) the gaps the eval found (German/French month names, `$25,000`-style amounts, row quotes that aren't the row's own line), then re-run the eval; (3) v2 directions in the spec's Out of Scope. After changing the prompt or schema format, re-record the demo (`uv run fieldwise-demo record`).

## Working preferences of the owner

- Wants v1 fast (target 2–3 days), but with a legit, production-looking UI — no shortcuts that look like prototypes.
- Likes to be consulted on design choices; give a recommendation with each question.
- Wants everything documented; keep spec, ADRs, glossary, README, and ticket checkboxes up to date as work lands. Add a new ADR when a new significant decision is made.
- Commit with clear messages and push. The repo is public: never commit `data/`, `.env`, keys, or real people's or companies' documents (test PDFs must be fictional).
- Prior art: the owner's earlier Data Onboarding Agent (Python, FastAPI, DuckDB, dbt, Postgres, MCP, MLflow, Next.js, Docker; human review queue; eval framework). Its patterns (review queue, eval harness, confident-wrong metric) are worth reusing.

## Open items

- Source check vs table layouts: largely solved by the single-line quoting rule (2026-11-29, sample invoice 6/6 verified). The fallback idea (accept a quote whose lines each appear on the page) is no longer needed unless the eval shows otherwise.
- Qwen sometimes expands abbreviations in quotes ("Rechnungsnummer" for "Rechnungsnr."), which correctly fails the source check; the retry didn't fix it on the German sample. (The German fixture is now a generated fictional invoice with the same text; live results above were on the earlier real one.)
- Qwen thinking is now off by default (owner's choice, 2026-11-29): same invoice, same 3 verified / 3 unverified, output 381 vs 3,376 tokens, 2 s vs 17 s, ~$0.001 vs ~$0.007. One difference: for `products` it returned the description line "Acme beeswax" instead of the name "Beeswax XL". Confirmed by the eval (2026-12-01): thinking off 95.5% vs on 98.7% accurate, 0 confident-wrong in both, at a fifth of the cost; kept off.
- Dates with non-English month names (`7. Mai 2014`, `20 mars 2023`) are `invalid` because only English names are parsed. Adding German/French/Spanish month names fits ADR 0016 (no ambiguity) — ask the owner whether to add it.
- Confirm with the owner before anything else outward-facing, such as deploying the demo or linking the project anywhere.
