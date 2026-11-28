# 0011: Testing seams and eval harness

Date: 2026-11-27 · Status: accepted

## Decision
- Primary test seam: the HTTP API, with the model client replaced by a fake that returns scripted extractions. Real PDFs are used so the text layer and source check run for real. Tests assert on API responses and exported file contents only.
- Eval harness: 10 hand-labeled public PDFs of mixed types, golden answers in a file, run through the real pipeline with the real model. Money, numbers, and dates compared exactly after normalization; text compared strict and fuzzy (~90% similarity), reported separately. Reports field accuracy, source-check catch rate, confident-wrong count, cost and latency per document, worst fields, and Sonnet vs Haiku comparison.
- The web UI is not automatically tested in v1.

## Consequences
- One substitution point keeps tests simple and behavior-focused.
- Quality claims are backed by measured numbers.
