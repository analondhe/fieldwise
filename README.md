# Fieldwise

Extract only the fields you choose from any PDF, with every value verified against the source document, reviewed by you, and exported as JSON, CSV, or Parquet.

> Status: design complete, implementation not started. See the [v1 spec](docs/spec/v1.md) and [tickets](.scratch/fieldwise-v1/issues/).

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
| Model | Claude (Sonnet 5.5 default) behind a provider-agnostic interface |
| PDF text layer | pdfplumber |
| Storage | SQLite + local data directory |
| Web | Next.js, TypeScript, Tailwind, shadcn/ui, TanStack Table |
| Tracing | MLflow |
| Exports | JSON, CSV, Parquet (pyarrow) |
| Run locally | Docker Compose |

## Repository layout

| Path | Contents |
|---|---|
| `api/` | FastAPI service (planned) |
| `web/` | Next.js app (planned) |
| `evals/` | Golden set and eval harness (planned) |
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

## Roadmap

**v1 tickets** (see `.scratch/fieldwise-v1/issues/`):

| # | Ticket | Blocked by |
|---|---|---|
| 01 | Walking skeleton: one PDF, text fields, end to end | — |
| 02 | Field definition builder and scalar types | 01 |
| 03 | Source check and lineage | 02 |
| 04 | Single automatic retry | 03 |
| 05 | Multi-document runs | 01 |
| 06 | Review grid and confirmation | 03, 05 |
| 07 | Exports and output filter | 06 |
| 08 | Table field type | 07 |
| 09 | MLflow tracing and cost | 01 |
| 10 | Eval harness | 04, 08, 09 |
| 11 | Demo mode and deployment | 07, 10 |

**v2:** agent-suggested fields, saved templates, exceptions-only batch review, Postgres, click-to-source highlighting, relevant-page routing, cross-field rules, OpenTelemetry export, retention policies, invoice reconciliation.
