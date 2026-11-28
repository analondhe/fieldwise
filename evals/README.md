# Evals

Placeholder for the eval harness (ticket 10, [ADR 0011](../docs/adr/0011-testing-and-evals.md)).

It will run the real extraction pipeline with the real model over 10 hand-labeled public PDFs
(the golden set) and report field accuracy (strict and fuzzy), source-check catch rate,
confident-wrong count, and cost and latency per document, comparing Sonnet and Haiku.
