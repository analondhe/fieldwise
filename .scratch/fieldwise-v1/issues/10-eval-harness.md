# 10: Eval harness

**What to build:** The builder runs one command to measure extraction quality on 10 hand-labeled public PDFs of mixed types (including at least two found online, spanning invoice and non-invoice documents, at least one with a table field). It runs the real pipeline and reports accuracy, source-check effectiveness, confident-wrong count, cost, and latency, and can compare models.

**Blocked by:** 04, 08, 09

**Status:** done

- [x] 10 public PDFs with licenses/sources recorded, plus a golden file with field definitions and expected values per document
- [x] One command runs the full pipeline (extraction, checks, retry) against the golden set
- [x] Comparison normalizes money, numbers, and dates exactly; text compared strict and fuzzy (~90% similarity)
- [x] Report: strict and fuzzy field accuracy, source-check catch rate, confident-wrong count, cost and latency per document, worst fields
- [x] Model selectable by configuration; a Sonnet vs Haiku comparison is run and recorded in the docs (owner's change: Qwen thinking off vs on instead, see notes)
- [x] Results saved to a file so runs can be compared over time

**Notes (2026-12-01):**
- Owner's choices, recorded in [ADR 0024](../../../docs/adr/0024-eval-harness.md): Qwen only, no Claude, so the comparison is Qwen3.8-27B thinking off vs on (replaces Sonnet vs Haiku); PDFs committed, public domain or permissive only; tables scored per cell with rows in order; results committed.
- Golden set (`evals/golden.yaml`, `evals/README.md`): IRS W-9 and W-4 (2026) and NIST SRM 2387 certificate (public domain, downloaded from irs.gov and nist.gov), the MIT sample invoice and its scan, the generated German invoice, and four new fictional documents (`evals/documents/make_documents.py`: receipt, French electricity bill, bank statement, 2-page lease). 156 scored values; 5 tables; every field type; English, German, French; absent fields.
- Harness: `api/src/fieldwise/evals/` (`golden.py`, `scoring.py`, `runner.py`, `report.py`, `cli.py`), command `uv run fieldwise-eval run|compare`. One run per document through the in-process HTTP API with a temporary data directory. Wrong = fails the fuzzy comparison; catch rate = wrong and not `verified`; confident-wrong = wrong and `verified`; also verified precision.
- Results (`docs/evals.md`): thinking off 95.5% accurate, 7 wrong, all caught, 0 confident-wrong, $0.0017 and 5.5 s per document; thinking on 98.7%, 2 wrong, all caught, 0 confident-wrong, $0.0091 and 12.1 s. Thinking stays off by default.
- Gaps found (checked in the eval runs' MLflow traces): German/French month names are `invalid`; `$25,000` is ambiguous and `invalid`; with thinking off, a boolean came back as a whole sentence, and the Azure row quotes were cells joined by line breaks, so all 16 table cells were `unverified`.
- The `evals/` placeholder folder from the design phase now holds the eval set.
- Tests: `api/tests/test_eval.py` (fake model client: scoring, catch rate, confident-wrong, missing rows, failed document, report, compare, golden-file checks). 253 tests in total.
