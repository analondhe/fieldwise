# 0005: Deterministic field statuses instead of model confidence

Date: 2026-11-27 · Status: accepted

## Context
LLM self-reported confidence scores are poorly calibrated and hard to defend.

## Decision
Each field gets a status computed by code:
- `missing` — no value returned
- `invalid` — fails type or constraint checks
- `unverified` — valid, but source text not found in the document
- `verified` — passes all checks

Precedence is missing → invalid → unverified → verified. Non-verified fields are retried once with a call for only those fields.

## Consequences
- Statuses mean something concrete and are reproducible.
- "Confident-wrong" (wrong but `verified`) becomes the key quality metric (see 0011).
