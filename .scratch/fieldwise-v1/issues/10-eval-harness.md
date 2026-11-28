# 10: Eval harness

**What to build:** The builder runs one command to measure extraction quality on 10 hand-labeled public PDFs of mixed types (including at least two found online, spanning invoice and non-invoice documents, at least one with a table field). It runs the real pipeline and reports accuracy, source-check effectiveness, confident-wrong count, cost, and latency, and can compare models.

**Blocked by:** 04, 08, 09

**Status:** ready-for-agent

- [ ] 10 public PDFs with licenses/sources recorded, plus a golden file with field definitions and expected values per document
- [ ] One command runs the full pipeline (extraction, checks, retry) against the golden set
- [ ] Comparison normalizes money, numbers, and dates exactly; text compared strict and fuzzy (~90% similarity)
- [ ] Report: strict and fuzzy field accuracy, source-check catch rate, confident-wrong count, cost and latency per document, worst fields
- [ ] Model selectable by configuration; a Sonnet vs Haiku comparison is run and recorded in the docs
- [ ] Results saved to a file so runs can be compared over time
