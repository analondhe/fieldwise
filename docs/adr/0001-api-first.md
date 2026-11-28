# 0001: API-first; web app consumes only the public API

Date: 2026-11-27 · Status: accepted

## Context
Fieldwise has two audiences: AP/operations users who want a UI, and developers who want to embed extraction in their pipelines.

## Decision
The HTTP API (FastAPI) is the primary product. The web app uses only public API endpoints — no private backdoors.

## Consequences
- Every UI capability is automatically available to developers.
- Tests at the API level cover the product's real behavior (see 0011).
- API design must be considered up front, not as an afterthought.
