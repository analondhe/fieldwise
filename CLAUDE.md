# CLAUDE.md

Fieldwise: extract user-selected fields from PDFs with code-verified statuses, human review, and JSON/CSV/Parquet export.

- Read `docs/spec/v1.md` before implementing anything; respect the ADRs in `docs/adr/`.
- Use the vocabulary in `docs/GLOSSARY.md` in code, tests, and docs.
- Work tickets in `.scratch/fieldwise-v1/issues/` in dependency order; check off acceptance criteria when done.
- Tests go through the HTTP API with the fake model client (ADR 0011). Don't test internals.
- Never let model output bypass the output filter (ADR 0006). Statuses come from code, not model confidence (ADR 0005).
- Never commit `data/`, `.env`, or API keys.
