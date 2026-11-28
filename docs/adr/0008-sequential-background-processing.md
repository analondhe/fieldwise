# 0008: Sequential processing in a background task with polling

Date: 2026-11-27 · Status: accepted

## Context
Runs of up to 20 PDFs take minutes — too long for a single HTTP request.

## Decision
Creating a run returns a run ID immediately. A FastAPI background task processes documents strictly one at a time. Clients poll the run for state and progress. No Celery/Redis in v1. A failed document is marked `failed` and the run continues.

## Consequences
- Simple, predictable, stays within API rate limits.
- Slower than parallel processing; parallelism is a v2 option.
- Background tasks die with the process; acceptable for single-user v1.

## Refinements
- [0014](0014-single-worker-thread.md): the background task is a single in-process worker thread with a queue, so processing is sequential across runs and observable in tests.
