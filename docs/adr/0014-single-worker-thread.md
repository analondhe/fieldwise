# 0014: A single in-process worker thread processes documents

Date: 2026-11-28 · Status: accepted · Refines: [0008](0008-sequential-background-processing.md)

## Context
ADR 0008 chose a FastAPI background task. Starlette's `BackgroundTasks` runs after the response but inside the same request cycle; under the test client the request does not return until processing has finished, so tests can never observe `pending` or `processing`. Separate background tasks for two runs created close together could also process documents concurrently, breaking "one document at a time".

## Decision
The API starts one worker thread with the app. Creating a run persists it and enqueues its ID; the worker takes runs from the queue and processes their documents strictly one at a time, across all runs. No Celery, Redis, or separate process. On startup, runs left `pending` are re-enqueued and documents left `processing` (the process died mid-document) are marked `failed`.

## Consequences
- Sequential processing holds globally, not just per run.
- Tests can pause the fake model client and observe every state transition through the API.
- Work still dies with the process (as in 0008), but restarts leave no run stuck in `processing`.
